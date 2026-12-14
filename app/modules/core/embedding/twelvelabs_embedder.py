"""TwelveLabs Marengo 3.0을 사용한 텍스트 임베딩. SDK는 선택 설치한다."""

from __future__ import annotations

import asyncio
import math
import os

from .interfaces import BaseEmbedder

TWELVELABS_DEFAULT_MODEL = "marengo3.0"
TWELVELABS_EMBEDDING_DIM = 512


class TwelveLabsEmbedder(BaseEmbedder):
    """문서와 질의를 같은 공간에 임베딩한다. 실패한 벡터는 저장하지 않는다."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str = TWELVELABS_DEFAULT_MODEL,
        output_dimensionality: int = TWELVELABS_EMBEDDING_DIM,
    ) -> None:
        if model_name != TWELVELABS_DEFAULT_MODEL or output_dimensionality != TWELVELABS_EMBEDDING_DIM:
            raise ValueError("TwelveLabs는 marengo3.0 모델과 512차원만 지원합니다.")
        key = (api_key or os.getenv("TWELVELABS_API_KEY") or "").strip()
        if not key:
            raise ValueError("TwelveLabs API 키가 필요합니다. TWELVELABS_API_KEY를 설정하세요.")
        try:
            from twelvelabs import TwelveLabs
        except ImportError as exc:
            raise ImportError("TwelveLabs SDK를 설치하세요. uv sync --extra twelvelabs") from exc

        super().__init__(model_name=model_name, output_dimensionality=TWELVELABS_EMBEDDING_DIM, api_key=key)
        self._client = TwelveLabs(api_key=key)

    def _embed_text(self, text: str) -> list[float]:
        if not text.strip():
            raise ValueError("빈 텍스트는 임베딩할 수 없습니다.")
        try:
            response = self._client.embed.create(model_name=self.model_name, text=text)
            result = response.text_embedding
            if response.model_name != self.model_name or result is None or result.error_message:
                raise ValueError("Invalid embedding response")
            segments = result.segments
            vector = segments[0].float_ if segments and len(segments) == 1 else None
        except Exception as exc:
            # SDK 오류 본문에 입력 텍스트가 포함될 수 있다.
            raise RuntimeError(f"TwelveLabs 임베딩 실패 ({type(exc).__name__})") from None
        if vector is None or not self.validate_embedding(vector):
            raise ValueError("TwelveLabs 응답에 유효한 512차원 벡터가 없습니다.")
        return list(vector)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # 실패 시 임의 벡터나 일부 결과를 반환하면 재색인 중 기존 문서를 덮어쓸 수 있다.
        return [self._embed_text(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_text(text)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        return await asyncio.to_thread(self.embed_query, text)

    def validate_embedding(self, embedding: object) -> bool:
        return (
            isinstance(embedding, list)
            and len(embedding) == self.output_dimensionality
            and all(type(v) in (float, int) and math.isfinite(v) for v in embedding)
            and any(embedding)
        )
