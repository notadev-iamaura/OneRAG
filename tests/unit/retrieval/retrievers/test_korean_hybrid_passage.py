import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app.modules.core.retrieval.retrievers import korean_hybrid_passage as ko


def test_body_only_lexical_scoring_and_offline_e5_merge(monkeypatch):
    records = [
        {"id": "z", "title": "공통", "content": "관련 문단"},
        {"id": "a", "title": "공통", "content": "나머지"},
    ]
    bm25 = Mock()
    bm25.search.return_value = [{"id": "z"}]
    monkeypatch.setattr(ko, "KoreanTokenizer", lambda: "korean")
    monkeypatch.setattr(ko, "BM25Index", lambda tokenizer: bm25)
    model, tokenizer = Mock(), Mock()
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(AutoModel=model, AutoTokenizer=tokenizer))
    inputs = []

    def encode(self, texts):
        inputs.extend(texts)
        return np.array([[1., 0.], [0., 1.]]) if len(texts) == 2 else np.array([[1., 0.]])

    monkeypatch.setattr(ko.KoreanHybridPassageRetriever, "encode", encode)
    r = ko.KoreanHybridPassageRetriever(records, "/local/encoder")
    assert r.rank("질문", 1) == ["z"]
    assert r.rank("질문", 80) == ["z", "a"]
    assert inputs[:2] == ["passage: 공통. 나머지", "passage: 공통. 관련 문단"]
    assert inputs[2:] == ["query: 질문", "query: 질문"]
    bm25.build.assert_called_once_with([{"id": "a", "content": "나머지"}, {"id": "z", "content": "관련 문단"}])
    model.from_pretrained.assert_called_once_with("/local/encoder", local_files_only=True, use_safetensors=True)
    tokenizer.from_pretrained.assert_called_once_with("/local/encoder", local_files_only=True)


def test_only_an_unambiguous_introduction_can_take_the_last_slot():
    docs = {key: {"id":key, "title":"새봄협회", "content": "소식"} for key in "abcdef"}
    docs["a"]["content"] = "《새봄협회》(봄)는 공익 단체이다."
    leads = ko._unique_introductions(docs)
    assert leads == {"새봄협회":"a"}
    scores = {"b":6.0,"c":5.0,"d":4.0,"e":3.0,"f":2.0}
    new = ko._include_introduction(scores, docs, leads, 4)
    assert sorted(new,key=lambda key:-new[key])[:4]==["b","c","d","a"]
    assert "a" not in scores and all(new[k]==scores[k]for k in scores)
    assert ko._include_introduction(new,docs,leads,4)==new
    tie = {**scores,"e":4.0}
    assert ko._include_introduction(tie,docs,leads,4)==tie
    docs["d"]["title"]="푸른학교"
    assert ko._include_introduction(scores,docs,leads,4)==scores
    docs["e"]["content"]="새봄협회는 오랜 역사를 자랑한다."
    assert not ko._unique_introductions(docs)


def test_empty_and_duplicate_ids_do_not_load_an_encoder():
    r = ko.KoreanHybridPassageRetriever([], "/not-used")
    assert r.rank("무엇?") == [] and r.rankings("무엇?") == ([], [], {})
    with pytest.raises(ValueError, match="nonnegative"):
        r.rank("무엇?", -1)
    d = {"id": "one", "title": "하나", "content": "두 문단"}
    with pytest.raises(ValueError, match="unique"):
        ko.KoreanHybridPassageRetriever([d, d], "/not-used")


def test_optional_dense_priority_preserves_an_early_semantic_only_hit():
    lexical = [f"lex-{i}" for i in range(6)] + ["shared"]
    dense = ["answer"] + [f"dense-{i}" for i in range(10)] + ["shared"]
    default = ko.fuse_rankings(lexical, dense, prefer_dense=False)
    stronger = ko.fuse_rankings(lexical, dense, prefer_dense=True)
    assert default["shared"] > default["answer"]
    assert stronger["shared"] < stronger["answer"]
    assert default.keys() == stronger.keys() == set(lexical + dense)
    assert stronger["lex-0"] > stronger["lex-1"]


def test_balanced_slot_preserves_leading_ranks_and_score_order():
    dense = {"a": 0.8, "b": 0.7, "c": 0.6, "d": 0.5, "e": 0.4}
    balanced = {"a": 0.9, "e": 0.8, "b": 0.7, "d": 0.6, "c": 0.5}
    result = ko.reserve_balanced_result(dense, balanced, 3)
    assert sorted(result, key=result.__getitem__, reverse=True) == ["a", "b", "e", "c", "d"]
    assert result["b"] > result["e"] > result["c"]
    assert dense["e"] == 0.4
    assert all(result[k] == dense[k] for k in ("a", "b", "c", "d"))


def test_balanced_slot_refuses_ties_missing_records_and_invalid_depths():
    dense = {"a": 0.7, "b": 0.7, "c": 0.5}
    balanced = {"a": 0.8, "b": 0.6, "c": 0.9}
    assert ko.reserve_balanced_result(dense, balanced, 2) == dense
    assert ko.reserve_balanced_result(dense, balanced, 4) == dense
    with pytest.raises(ValueError, match="same passages"):
        ko.reserve_balanced_result(dense, {"a": 0.9}, 2)
    with pytest.raises(ValueError, match="at least two"):
        ko.KoreanHybridPassageRetriever([], "/not-used", balanced_depth=1)


@pytest.mark.asyncio
async def test_balanced_slot_is_opt_in_and_shared_by_sync_and_agent_search(monkeypatch):
    docs = [{"id": k, "title": "제목", "content": "본문"} for k in "abcdefghijklmnopqrst"]
    index = Mock()
    index.search.return_value = [{"id": "t"}]
    monkeypatch.setattr(ko, "KoreanTokenizer", lambda: None)
    monkeypatch.setattr(ko, "BM25Index", lambda tokenizer: index)
    monkeypatch.setitem(
        sys.modules, "transformers", SimpleNamespace(AutoModel=Mock(), AutoTokenizer=Mock())
    )

    def encode(self, texts):
        if len(texts) == 1:
            return np.array([[1.0]])
        return np.ones((len(texts), 1))

    monkeypatch.setattr(ko.KoreanHybridPassageRetriever, "encode", encode)
    r = ko.KoreanHybridPassageRetriever(docs, "/local", balanced_depth=2)
    base = ko.KoreanHybridPassageRetriever(docs, "/local")
    assert r.rank("질문", 2) == base.rank("질문", 2)
    base.prefer_dense = r.prefer_dense = True
    assert r.rank("질문", 1) == base.rank("질문", 1)
    assert base.rank("질문", 2) == ["a", "b"]
    assert r.rank("질문", 2) == ["a", "t"]
    hits = await r.search("질문", top_k=2)
    assert [hit.id for hit in hits] == r.rank("질문", 2)
    assert len(hits) == 2 and hits[0].score >= hits[1].score
