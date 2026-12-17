"""Check the selectable acceleration path without requiring local QA weights."""

from dataclasses import replace

import pytest

from app.modules.core.agent.extractive_reader import ExtractiveReaderConfig
from app.modules.core.generation.korean_mlx_encoder import LocalEncoder, batches
from scripts.rag_chat_model_comparison import profiles


def test_acceleration_requires_an_explicit_half_precision_joint_reader(tmp_path):
    base, candidate = profiles("tydi", tmp_path, tmp_path, "mps", mps_half=True)
    assert not ExtractiveReaderConfig(**base).mlx_encoder
    cfg = ExtractiveReaderConfig(**candidate)
    assert not cfg.mlx_encoder
    with pytest.raises(ValueError):
        replace(cfg, device="mlx", mps_half=False)
    assert replace(cfg, mlx_encoder=True).mlx_encoder
    for bad in [{"mps_half": False}, {"mlx_encoder": 1}, {"device": "cpu"}]:
        with pytest.raises(ValueError):
            replace(cfg, **{"mlx_encoder": True, **bad})


def test_grouping_preserves_all_slots_and_bounds_padding():
    assert not batches([])
    lengths = [12, 490, 1, 512, 512, 510, 509, 10]
    groups = batches(lengths)
    assert sorted(i for group in groups for i in group) == list(range(len(lengths)))
    for group in groups:
        largest = max(lengths[i] for i in group)
        assert len(group) * largest <= 2048
        assert all(4 * lengths[i] >= 3 * largest for i in group)
    for invalid in (0, -1, 513):
        with pytest.raises(ValueError):
            batches([10, invalid])


@pytest.mark.parametrize("qa", [True, False])
def test_both_heads_match_torch_on_valid_tokens(tmp_path, qa):
    mx = pytest.importorskip("mlx.core")
    torch = pytest.importorskip("torch")
    if not mx.metal.is_available():
        pytest.skip("Apple GPU required for the optional encoder")
    from transformers import (
        RobertaConfig,
        RobertaForQuestionAnswering,
        RobertaForSequenceClassification,
    )

    spec = RobertaConfig(
        vocab_size=32, hidden_size=32, num_hidden_layers=2, num_attention_heads=4,
        intermediate_size=64, type_vocab_size=1, num_labels=2 if qa else 1, pad_token_id=1,
        max_position_embeddings=514,
    )
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(109)
        model = (RobertaForQuestionAnswering if qa else RobertaForSequenceClassification)(spec).eval()
    model.save_pretrained(tmp_path, safe_serialization=True)
    fast = LocalEncoder(tmp_path, qa=qa)
    ids = torch.tensor([[0, 2, 1, 1, 1], [0, 4, 6, 7, 2], [0, 8, 3, 2, 1]])
    mask = (ids != 1).long()
    with torch.inference_mode():
        ref, result = model(ids, mask), fast(ids, mask)
        if qa:
            for name in ("start_logits", "end_logits"):
                torch.testing.assert_close(
                    getattr(ref, name)[mask.bool()], getattr(result, name)[mask.bool()],
                    rtol=0.01, atol=0.002,
                )
        else:
            torch.testing.assert_close(ref.logits, result.logits, rtol=0.01, atol=0.002)
    for bad in ((ids, 1 - mask), (ids + 33, mask), (ids, mask, ids)):
        with pytest.raises(ValueError):
            fast(*bad)
