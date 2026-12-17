"""Experimental FP16 inference for the two local Korean RoBERTa checkpoints."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np


def batches(lengths: list[int], budget: int = 2048) -> list[list[int]]:
    """Group similar lengths; every sequence contributes exactly once."""
    result: list[list[int]] = []
    for i in sorted(range(len(lengths)), key=lambda j: -lengths[j]):
        length = lengths[i]
        if not 0 < length <= 512:
            raise ValueError("Invalid encoder input length")
        if result:
            last = result[-1]
            longest = lengths[last[0]]
            if (len(last) + 1) * longest <= budget and 4 * length >= 3 * longest:
                last.append(i)
                continue
        result.append([i])
    return result


def require_metal() -> None:
    """Fail before starting a benchmark when the optional backend is absent."""
    try:
        import mlx.core as mx
    except ImportError as exc:
        raise RuntimeError("Install mlx in the benchmark environment on Apple silicon") from exc
    if not mx.metal.is_available():
        raise ValueError("MLX inference requires an Apple GPU")


class LocalEncoder:
    """Use the original safetensors, token IDs and attention masks. No answer cache."""

    def __init__(self, path: Path, *, qa: bool):
        require_metal()
        import mlx.core as mx

        spec = json.loads((path / "config.json").read_bytes())
        head = "RobertaForQuestionAnswering" if qa else "RobertaForSequenceClassification"
        fixed = {
            "model_type": "roberta", "type_vocab_size": 1, "hidden_act": "gelu",
            "architectures": [head], "position_embedding_type": "absolute",
        }
        if any(spec.get(k) != v for k, v in fixed.items()):
            raise ValueError("Expected a local RoBERTa checkpoint and Apple GPU")
        self.config = SimpleNamespace(type_vocab_size=1)
        self.qa = qa
        self.padding = int(spec["pad_token_id"])
        self.layers = int(spec["num_hidden_layers"])
        self.heads = int(spec["num_attention_heads"])
        self.dim = int(spec["hidden_size"])
        self.eps = float(spec["layer_norm_eps"])
        self.vocab = int(spec["vocab_size"])
        if self.dim % self.heads or spec["max_position_embeddings"] < 513 + self.padding:
            raise ValueError("Incompatible RoBERTa dimensions")
        weights = mx.load(str(path / "model.safetensors"))
        if not isinstance(weights, dict):
            raise ValueError("Expected named safetensors weights")
        key = "qa_outputs.weight" if qa else "classifier.out_proj.weight"
        if key not in weights or weights[key].shape != (2 if qa else 1, self.dim):
            raise ValueError("Incompatible output head")
        self.weights = {k: v.astype(mx.float16) for k, v in weights.items()}
        mx.eval(self.weights)

    def _encode(self, ids: Any, mask: Any) -> Any:
        import mlx.core as mx
        from mlx.nn import gelu

        w = self.weights
        batch, length = ids.shape
        width = self.dim // self.heads

        def norm(key: str, x: Any) -> Any:
            return mx.fast.layer_norm(x, w[key + ".weight"], w[key + ".bias"], self.eps)

        def linear(key: str, x: Any) -> Any:
            return mx.addmm(w[key + ".bias"], x, w[key + ".weight"].T)

        active = ids != self.padding
        pos = mx.cumsum(active.astype(mx.int32), axis=1) * active + self.padding
        p = "roberta.embeddings."
        x = norm(
            p + "LayerNorm",
            w[p + "word_embeddings.weight"][ids] + w[p + "token_type_embeddings.weight"][0]
            + w[p + "position_embeddings.weight"][pos],
        )
        # The tokenizer mask and the position padding ID can differ.
        padding = mx.where(mask[:, None, None, :], 0.0, -65504.0).astype(mx.float16)
        for i in range(self.layers):
            block = f"roberta.encoder.layer.{i}."
            q, k, v = [
                linear(block + "attention.self." + key, x)
                .reshape(batch, length, self.heads, width).transpose(0, 2, 1, 3)
                for key in ("query", "key", "value")
            ]
            y = mx.fast.scaled_dot_product_attention(q, k, v, scale=width ** -0.5, mask=padding)
            y = y.transpose(0, 2, 1, 3).reshape(batch, length, self.dim)
            x = norm(block + "attention.output.LayerNorm", x + linear(block + "attention.output.dense", y))
            y = gelu(linear(block + "intermediate.dense", x))
            x = norm(block + "output.LayerNorm", x + linear(block + "output.dense", y))
        if self.qa:
            return linear("qa_outputs", x)
        return linear("classifier.out_proj", mx.tanh(linear("classifier.dense", x[:, 0])))

    def __call__(self, input_ids: Any, attention_mask: Any, token_type_ids: Any = None) -> Any:
        import mlx.core as mx
        import torch

        ids = input_ids.numpy()
        mask = attention_mask.numpy()
        if ids.ndim != 2 or not ids.size or mask.shape != ids.shape or ids.min() < 0 or ids.max() >= self.vocab:
            raise ValueError("Invalid input IDs")
        lengths = mask.sum(axis=1).tolist()
        if not np.array_equal(mask, np.arange(ids.shape[1]) < np.asarray(lengths)[:, None]):
            raise ValueError("Only right-padded batches are supported")
        if token_type_ids is not None and token_type_ids.any():
            raise ValueError("Unexpected segment IDs")
        shape = (*ids.shape, 2) if self.qa else (len(ids), 1)
        output = np.zeros(shape, dtype=np.float32)
        for order in batches(lengths):
            width = lengths[order[0]]
            result = self._encode(mx.array(ids[order, :width].astype(np.int32)),
                                  mx.array(mask[order, :width].astype(bool)))
            numbers = np.asarray(result.astype(mx.float32))
            if self.qa:
                output[order, :width] = numbers
            else:
                output[order] = numbers
        logits = torch.from_numpy(output)
        if self.qa:
            return SimpleNamespace(start_logits=logits[:, :, 0], end_logits=logits[:, :, 1])
        return SimpleNamespace(logits=logits)
