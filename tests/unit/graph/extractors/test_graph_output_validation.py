"""Graph extraction must isolate malformed records and never create phantom edges."""

import json
from unittest.mock import AsyncMock

import pytest

from app.modules.core.graph.extractors import LLMEntityExtractor, LLMRelationExtractor
from app.modules.core.graph.models import Entity


@pytest.mark.asyncio
async def test_mixed_rows_preserve_usable_entities_and_limit_valid_names():
    rows = [None, {"name": ""}, {"name": ["invalid"]},
            {"name": " 서울 ", "type": "city", "properties": {"n": 20, "tags": ["capital"]}},
            {"name": "부산"}]
    model = AsyncMock()
    model.generate.return_value = f"추출한 결과입니다.\n```json\n{json.dumps(rows)}\n```"
    entities = await LLMEntityExtractor(model, {"max_entities": 1}).extract("서울과 부산")
    assert [(e.name, e.type, e.properties) for e in entities] == [("서울", "city", {"n": 20})]


@pytest.mark.asyncio
@pytest.mark.parametrize("output", ['{"nested":[{"name":"X"}]}', '[{"name":"X"}', '[] [{"name":"X"}]'])
async def test_non_array_payload_is_not_mined_for_nested_entities(output):
    model = AsyncMock()
    model.generate.return_value = output
    assert await LLMEntityExtractor(model).extract("자료") == []


@pytest.mark.asyncio
async def test_relation_endpoints_weights_and_exact_source_provenance():
    model = AsyncMock()
    text = "📎 근거. A와 B가 제휴했다."
    quote = "A와 B가 제휴했다."
    row = {"source": "A", "target": "B", "type": "partner"}
    model.generate.return_value = json.dumps([
        None, {**row, "source": "C"}, {**row, "source": []},
        *[{**row, "weight": value} for value in ["NaN", True, -0.1, "oops", 1.5, None]],
        {**row, "weight": "0.75", "evidence_text": quote,
         "properties": {"evidence_char_start": 0, "evidence_char_end": 1, "note": "OK"}},
        row,
    ])
    entities = [Entity(name=n, type="org", id=f"id-{n}") for n in "AB"]
    result = await LLMRelationExtractor(model, {"max_relations": 1}).extract(text, entities)
    assert len(result) == 1
    edge = result[0]
    assert (edge.source_id, edge.target_id, edge.weight) == ("id-A", "id-B", 0.75)
    assert edge.properties == {"evidence_text": quote, "evidence_char_start": text.index(quote),
                               "evidence_char_end": len(text), "note": "OK"}


@pytest.mark.asyncio
@pytest.mark.parametrize("quote", ["없는 근거", "중복", "", None])
async def test_unverified_or_ambiguous_evidence_is_not_persisted(quote):
    model = AsyncMock()
    model.generate.return_value = json.dumps([{"source": "A", "target": "B",
        "properties": {"evidence_text": quote, "evidence_char_start": True, "evidence_char_end": 3,
                       "evidence_sentence_index": 7, "relation_id": "invented"}}])
    entities = [Entity(name=n, type="org", id=n) for n in "AB"]
    result = await LLMRelationExtractor(model).extract("중복 중복", entities)
    assert len(result) == 1 and not result[0].properties


@pytest.mark.asyncio
async def test_ambiguous_same_name_does_not_attach_edge_to_last_entity():
    model = AsyncMock()
    model.generate.return_value = '[{"source":"A","target":"B"}]'
    entities = [Entity(name=n, type="org", id=str(i)) for i, n in enumerate("AAB")]
    assert await LLMRelationExtractor(model).extract("A와 B", entities) == []


@pytest.mark.asyncio
async def test_verified_offsets_can_disambiguate_repeated_quotes():
    model = AsyncMock()
    model.generate.return_value = json.dumps([{
        "source": "A", "target": "B",
        "evidence": {"evidence_text": "제휴", "evidence_char_start": 3, "evidence_char_end": 5},
    }])
    entities = [Entity(name=n, type="org", id=n) for n in "AB"]
    result = await LLMRelationExtractor(model).extract("제휴 제휴", entities)
    assert result[0].properties == {
        "evidence_text": "제휴", "evidence_char_start": 3, "evidence_char_end": 5,
    }
