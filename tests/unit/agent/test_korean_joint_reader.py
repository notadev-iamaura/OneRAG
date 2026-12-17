from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest

from app.lib.llm_client import OllamaLLMClient
from app.modules.core.agent import extractive_reader as agent
from app.modules.core.generation.korean_joint_reader import Reading, prompt, rerank, resolve
from app.modules.core.generation.korean_span_reader import _cited_span


def profile(**kwargs):
    config = {
        "implementation": "generative",
        "boundary_model_dir": "/reader",
        "sufficiency_model_dir": "/verifier",
        "evidence_policy": "joint_korean_span",
    }
    return agent.ExtractiveReaderConfig(**{**config, **kwargs})


def reading(body, answer, key="S1", support=3, score=12):
    start = body.index(answer)
    doc = {"title": "안내", "content": body, "id": key}
    return Reading(doc, _cited_span(body, 0, key, start, start + len(answer), score), support)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"boundary_model_dir": ""},
        {"sufficiency_model_dir": ""},
        {"rescue_refusals": True, "top_k": 1},
        {"sufficiency_threshold": 1},
        {"rescue_span_threshold": 2},
        {"implementation": "en_generative"},
        {"mps_half": True},
        {"mps_half": True, "device": "cuda"},
        {"mps_half": "false", "device": "mps"},
        {"focused_prompt": "false"},
        {"focused_prompt": True, "evidence_policy": "original"},
        {"mps_half": True, "device": "mps", "evidence_policy": "original"},
    ],
)
def test_joint_reader_has_separate_configuration(kwargs):
    with pytest.raises(ValueError):
        profile(**kwargs)


@pytest.mark.asyncio
async def test_real_assembly_checks_locality_and_uses_original_offsets(monkeypatch):
    first = reading("신청비는 12만원이다.", "12만원")
    second = reading("🗓️  공지다.접수 마감은 5월이다.\n  신청비는 3만원이다.", "3만원", "S2")
    evidence = {
        r.document["id"]: ({"title": "안내"}, r.document["content"]) for r in [first, second]
    }
    model = AsyncMock(spec=OllamaLLMClient)
    model.base_url = "https://example.org"
    question = "5월에 마감하는 신청비는 얼마인가요?"
    with pytest.raises(ValueError, match="local client"):
        await agent.extract_from_sources(profile(), model, question, evidence)
    model.generate_text.assert_not_awaited()
    reader, support = Mock(), Mock()
    reader.propose.return_value = [[first.span], [second.span]]
    support.scores.return_value = [-3, 6]
    monkeypatch.setattr(agent, "_load_reader", lambda *_: reader)
    monkeypatch.setattr(agent, "_load_sufficiency", lambda *_: support)
    model.base_url = "http://127.0.0.1:8100"
    model.generate_text.return_value = "3만원"
    result = await agent.extract_from_sources(profile(), model, question, evidence)
    assert result is not None
    answer, citation = result
    body = second.document["content"]
    assert answer == body[citation["answer_start"] : citation["answer_end"]] == "3만원"
    assert (
        citation["cited_sentences"]
        == [body[citation["quote_start"] : citation["quote_end"]]]
        == ["신청비는 3만원이다."]
    )
    assert model.generate_text.await_args.kwargs["require_complete"] is True
    model.generate_text.assert_awaited_once()
    support.scores.return_value = [2]
    with pytest.raises(ValueError):
        await agent.extract_from_sources(profile(), model, question, evidence)
    model.generate_text.assert_awaited_once()


@pytest.mark.parametrize(
    "raw", ["[2] 서울", "[1] 세종", "[1] 서울\n추가 설명", "서울", "", "NONE.", "[1] 서 울"]
)
def test_malformed_and_uncited_replies_are_errors(raw):
    r = reading("본부는 서울에 있다.", "서울")
    question = "본부는 어디에 있는가?"
    with pytest.raises(ValueError):
        resolve(question, [r], prompt(question, [r])[1], raw)


def test_invalid_proposals_and_nan_fail_before_generation():
    r = reading("행사 장소는 전주다.", "전주")
    for invalid in [
        replace(r.span, start=-1),
        replace(r.span, score=float("nan")),
        replace(r.span, source_id="S2"),
    ]:
        with pytest.raises(ValueError):
            replace(r, span=invalid)
    with pytest.raises(ValueError):
        replace(r, support=float("inf"))


@pytest.mark.parametrize(
    ("support", "score", "expected"), [(3, 12, True), (0, 12, False), (3, -1, False)]
)
def test_refusal_needs_both_local_models_to_recover(support, score, expected):
    r = reading("접수는 전주에서 한다.", "전주", support=support, score=score)
    q = "접수하는 도시는 어디인가요?"
    assert bool(resolve(q, [r], prompt(q, [r])[1], "NONE")) is expected


def test_complete_name_and_late_mention_are_retained():
    body = "이전 행사. " * 900 + "올해는 국제 수학 경시 대회를 연다."
    r = reading(body, "수학 경시 대회")
    q = "올해 열리는 대회 이름은?"
    payload, refs = prompt(q, [r])
    assert len(payload) < len(body)
    result = resolve(q, [r], refs, f"[{len(refs)}] 국제 수학 경시 대회")
    assert result["start"] == body.index("국제")
    assert result["answer"] == "국제 수학 경시 대회"
    assert result["quote"] == body[result["quote_start"] : result["quote_end"]]


@pytest.mark.parametrize(
    ("body", "answer", "raw", "question", "expected"),
    [
        (
            "단말기는 2만원짜리 수신기를 쓴다.",
            "수신기",
            "[1] 2만원짜리 수신기",
            "단말기 가격은 얼마인가요?",
            "2만원",
        ),
        ("박서준 씨가 참석했다.", "박서준", "[1] 박서준 씨", "누구인가요?", "박서준"),
        ("KFA 전국 축구 대회가 열렸다.", "축구 대회", "NONE", "열린 경기는?", "KFA 전국 축구 대회"),
        ("참가비는 10만원이다.", "1", "[1] 10만원", "참가비는 얼마인가요?", "10만원"),
        ("시는 하늘중학교를 찾았다.", "학교", "[1] 하늘중학교", "시에서 찾은 곳은?", "하늘중학교"),
        (
            "은행은 2022년에 수익을 냈다. 2022년에 은행은 수익과 영업이익을 공시했다.",
            "2022년",
            "[1] 2022년",
            "은행은 영업이익을 언제 공시했는가?",
            "2022년",
        ),
    ],
)
def test_extent_and_occurrence(body, answer, raw, question, expected):
    item = reading(body, answer)
    result = resolve(question, [item], prompt(question, [item])[1], raw)
    assert result["answer"] == body[result["start"] : result["end"]] == expected
    assert result["quote"] == body[result["quote_start"] : result["quote_end"]]
    assert result["start"] == body.rindex(expected)


def test_label_repair_needs_matching_literal_and_same_document():
    q = "올해 개최 도시는?"
    items = [
        reading("작년에는 부산이었다. 올해는 서울이다.", "서울"),
        reading("장소는 강릉이다.", "강릉", "S2"),
    ]
    refs = prompt(q, items)[1]
    assert resolve(q, items, refs, "[1] 서울")["start"] == items[0].span.start
    for raw in ["[3] 서울", "[2] 부산", "[9] 서울"]:
        with pytest.raises(ValueError):
            resolve(q, items, refs, raw)


def test_two_articles_compete_and_eight_passages_have_a_bounded_shortlist():
    r = [
        reading(
            f"본부 {i}호점의 장소는 남해다.",
            "남해",
            key=f"S{i}",
            support=(6 if i == 6 else 1),
            score=(3 if i == 6 else -3),
        )
        for i in range(8)
    ]
    assert rerank("장소는?", [r[0], r[6]]) == [r[6]]
    assert rerank("장소는?", r) == [r[6], r[0], r[1]]
    assert profile(top_k=8).top_k == 8
    with pytest.raises(ValueError):
        profile(top_k=9)
    with pytest.raises(ValueError):
        profile(top_k=8, evidence_policy="original")


@pytest.mark.parametrize(
    ("question", "body", "raw", "ok"),
    [
        ("2019년 사업비는 얼마였는가?", "2020년 사업비는 20만원이다.", "[1] 20만원", False),
        ("2019년 사업비는 얼마였는가?", "2019년 사업비는 20만원이다.", "[1] 20만원", True),
        ("비용이 증가한 규모는?", "비용은 20만원 감소했다.", "[1] 20만원", False),
        ("비용이 감소한 규모는?", "비용은 20만원 감소했다.", "[1] 20만원", True),
        ("한마음회사의 비용은?", "새봄식품의 비용은 20만원이다.", "NONE", False),
        ("새봄식품의 비용은?", "새봄식품의 비용은 20만원이다.", "NONE", True),
        ("최대 지원금은 얼마인가?", "지원금은 20만원이다.", "NONE", False),
    ],
)
def test_evidence_must_agree_with_date_subject_and_direction(question, body, raw, ok):
    item = reading(body, "20만원")
    result = resolve(question, [item], prompt(question, [item])[1], raw)
    assert bool(result) is ok


@pytest.mark.parametrize(
    ("body", "question", "expected"),
    [
        (
            "보건위원회 김민지 의원이 참석했다. 기조연설은 김민지 의원이 맡았다.",
            "기조연설자의 소속 단체는?",
            True,
        ),
        (
            "보건위원회 김민지 의원이 참석했다. 기조연설은 이민재 의원이 맡았다.",
            "기조연설자의 소속 단체는?",
            False,
        ),
        (
            "보건위원회 김민지 의원이 참석했다. 기조연설은 김민지 박사가 맡았다.",
            "기조연설자의 소속 단체는?",
            False,
        ),
        (
            "보건위원회 김민지 의원이 참석했다. 기조연설은 김민지 의원과 김현수 의원이 맡았다.",
            "기조연설자의 소속 단체는?",
            False,
        ),
        (
            "보건위원회 김민지 의원이 참석했다. 기조연설은 김민지 의원이 맡았다.",
            "행사의 주관사는?",
            False,
        ),
        (
            "보건위원회 김민지 의원이 참석했다. 기조연설은 김민지 의원이 맡았다. 보건위원회도 지원했다.",
            "기조연설자의 소속 단체는?",
            False,
        ),
        (
            "환경보건위원회 김민지 의원이 참석했다. 기조연설은 김민지 의원이 맡았다.",
            "기조연설자의 소속 단체는?",
            False,
        ),
    ],
)
def test_affiliation_requires_identical_unambiguous_name_and_title(body, question, expected):
    item = reading(body, "김민지")
    refs = prompt(question, [item])[1]
    if not expected:
        with pytest.raises(ValueError):
            resolve(question, [item], refs, "[2] 보건위원회")
        return
    result = resolve(question, [item], refs, "[2] 보건위원회")
    assert result["quote"] == body
    assert result["answer"] == body[result["start"] : result["end"]] == "보건위원회"


@pytest.mark.parametrize(
    ("body", "question", "candidate", "response", "expected"),
    [
        (
            "신입 30명이 수상했다. 신입 부문은 경쟁이 치열했다.",
            "어느 부문에서 수상했나?",
            "신입 부문",
            "[1] 신입 30명",
            "신입 부문",
        ),
        (
            "전문가 30명이 수상했다. 신입 부문은 경쟁이 치열했다.",
            "어느 부문에서 수상했나?",
            "신입 부문",
            "[1] 전문가 30명",
            "전문가 30명",
        ),
        (
            "3일 발표했다. 발표한 지 이틀 만인 5일에 수정했다.",
            "발표한 날짜는?",
            "3일",
            "[2] 5일",
            "3일",
        ),
        ("3일 발표했다. 5일에 수정했다.", "수정한 날짜는?", "3일", "[2] 5일", "5일"),
    ],
)
def test_supporting_reading_has_to_match_requested_fact(
    body, question, candidate, response, expected
):
    r = reading(body, candidate)
    result = resolve(question, [r], prompt(question, [r])[1], response)
    assert result["answer"] == body[result["start"] : result["end"]] == expected


@pytest.mark.asyncio
async def test_no_generation_when_every_passage_fails_both_gates():
    from app.modules.core.generation.korean_joint_reader import read

    model = AsyncMock()
    rows = [reading("지난해의 기록.", "지난해", support=-1, score=0)]
    assert await read(model, "기록이 나온 해는?", rows) is None
    model.generate_text.assert_not_awaited()


def test_repeated_answers_need_an_exactly_supported_literal_and_distinct_valid_references():
    a = reading("대회 개최지는 한빛 마을이다.", "한빛 마을")
    b = reading("행사장은 한빛마을이며 버스는 달빛에서 온다.", "한빛마을", "S2")
    q = "개최지는 어디인가?"
    refs = prompt(q, [a, b])[1]
    assert resolve(q, [a, b], refs, "[1] 한빛 마을\n[2] 한빛마을")["source_id"] == "S1"
    for raw in (
        "[1] 한빛 마을\n[2] 달빛",
        "[1] 한빛 마을\n[1] 한빛 마을",
        "[1] 한빛 마을\n[3] 한빛 마을",
    ):
        with pytest.raises(ValueError):
            resolve(q, [a, b], refs, raw)


def test_disallow_substrings_of_numbers_and_product_ids():
    for text, candidate in [("참가자는 128명이다.", "28명"), ("행사 번호는 A300이다.", "A30")]:
        r = reading(text, candidate)
        q = "해당 번호는?"
        with pytest.raises(ValueError, match="identifier"):
            resolve(q, [r], prompt(q, [r])[1], f"[1] {candidate}")


@pytest.mark.parametrize("counter", ["번", "회", "명", "개", "건"])
def test_an_indefinite_amount_does_not_establish_an_exact_number(counter):
    from app.modules.core.generation.korean_fact_scope import vague_count

    question = f"행사 기록에는 총 몇 {counter}이라고 나왔나요?"
    for text in ("수많은 사례", "여러 차례", "무수히 많은 기록", "다수의 지원자"):
        assert vague_count(question, text)
    for text in (f"120{counter}", f"두 {counter}", f"여러 지역에서 3{counter}"):
        assert not vague_count(question, text)
    assert not vague_count("대략 몇 번인가요?", "수차례")
    assert not vague_count("몇 번째로 큰가요?", "여러 도시 중 두 번째")


def test_old_rule_and_replacement_must_not_swap_roles():
    from app.modules.core.generation.korean_fact_scope import superseded_value

    text = "기존에는 할인 한도가 20만원이었지만 앞으로는 45만원으로 바뀐다."
    assert superseded_value("변경 후 한도는?", text, text.index("20"))
    assert not superseded_value("변경 후 한도는?", text, text.index("45"))
    assert not superseded_value("기존 한도는?", text, text.index("20"))
    assert not superseded_value("변경 전과 변경 후 차이는?", text, text.index("20"))


def test_ambiguous_day_still_needs_the_model_unless_boundaries_agree():
    from app.modules.core.generation.korean_literal_choice import confident

    body = "협약은 지난 12일에 체결했고 다음 12일에 시행한다."
    query = "협약을 체결한 날짜는 언제인가요?"
    primary = reading(body, "12일")
    alt = reading(body, "지난 12일").span
    assert confident(query, replace(primary, alternatives=(alt,)))
    last = body.rindex("12일")
    other = _cited_span(body, 0, "S1", last, last + 3, 11)
    assert not confident(query, replace(primary, alternatives=(alt, other)))
    assert not confident("협약의 마감일은 언제인가요?", replace(primary, alternatives=(alt,)))


@pytest.mark.asyncio
async def test_no_generation_when_a_strong_negative_has_no_named_topic():
    from app.modules.core.generation.korean_joint_reader import read

    model = AsyncMock()
    candidate = reading("봄에는 노란 꽃이 핀다.", "노란 꽃", support=-5)
    assert await read(model, "겨울에 볼 수 있는 꽃은?", [candidate]) is None
    model.generate_text.assert_not_awaited()


def test_keep_year_references_and_competing_documents():
    from app.modules.core.generation.korean_joint_reader import _no_supported_generation

    first = reading("대회는 2022년에 열렸다.", "2022년", support=-5)
    second = reading("2025년까지 가장 넓은 곳은 서해다.", "서해", key="S2", score=2)
    assert not _no_supported_generation("대회는 몇 년에 열렸나요?", [first])
    assert not _no_supported_generation("안내 내용은?", [first])
    q = "2025년 기준 가장 넓은 곳은?"
    assert not _no_supported_generation(q, [first, second])
    assert _no_supported_generation("2024년까지 가장 넓은 곳은?", [second])


def test_replacement_amount_needs_review():
    from app.modules.core.generation.korean_joint_reader import _no_supported_generation

    text = "기존에는 5만원이었지만 앞으로는 10만원이다."
    assert not _no_supported_generation("변경 후 금액은?", [reading(text, "5만원", score=-1)])


def test_same_day_context_requires_a_link_and_preserves_answer_coordinates():
    from app.modules.core.generation.korean_joint_reader import _same_day_context

    query = "어린이박람회에 강하늘 대표가 참석한 날짜는?"
    for tail, expected in (
        (" 이날 강하늘 대표가 축사를 했다.", True),
        (" 당일 강하늘 대표가 참석했다.", True),
        (" 이튿날 강하늘 대표가 참석했다.", False),
        (" 이날 참석했다는 보도를 강하늘 대표가 반박했다.", False),
        (" 이날 이수연 연구원이 발표했다.", False),
        (" 이날 강하늘 대표가 24일에 참석하겠다고 밝혔다.", False),
    ):
        first = "행사는 23일에 열렸다."
        item = reading(first + tail, "23일")
        original = {**vars(item.span), "quote": first, "quote_end": len(first)}
        selected = _same_day_context(query, item, original)
        assert selected["quote"] == (first + tail if expected else first)
        assert selected["start"] == original["start"] and selected["end"] == original["end"]


def test_challenger_must_clear_the_span_threshold_before_verification(monkeypatch):
    item = reading("서울 행사", "서울", score=8)
    reader, verifier = Mock(), Mock()
    reader.propose.return_value = [[item.span]]
    monkeypatch.setattr(agent, "_load_reader", lambda p: reader)
    monkeypatch.setattr(agent, "_load_sufficiency", verifier)
    assert not agent._joint_readings(profile(), "행사 장소는?", [item.document], challenger=True)
    verifier.assert_not_called()


def test_weak_article_pruning_keeps_ties_and_short_queries():
    q = "우리마을 도서관 전시회 일정은?"
    strong = {"title": "우리마을", "content": "도서관 전시회 일정"}
    other = {"title": "산책", "content": "공원"}
    docs = [strong, other, other, other, other]
    assert not agent._competitive_articles(q, docs)
    assert agent._competitive_articles(q, [*docs, strong])
    assert agent._competitive_articles("공원", docs)


def test_prefix_requires_unique_subject_and_margin_across_all_results():
    question = "우리마을 도서관 전시회 일정은?"
    strong = {"title": "우리마을", "content": "도서관 전시회 일정"}
    rest = [{"title": f"행사{i}", "content": "문화 산책"} for i in range(7)]
    assert agent._article_prefix(question, [strong, *rest]) == 1
    assert agent._article_prefix(question, [strong, strong, *rest]) == 4
    assert agent._article_prefix(question, [strong, {**strong, "title": "우리마을 도서관"}, *rest]) == 4
    assert agent._article_prefix(question, [strong, *rest[:6], strong]) == 4
    assert agent._article_prefix(question, [strong, *rest[:6], {**strong, "content": ""}]) == 4
    assert agent._article_prefix("공원", [strong, *rest]) == 4


@pytest.mark.parametrize("support, batches", [(5, [1]), (1, [1, 3])])
def test_prefix_reuses_first_reading_and_restores_indices(monkeypatch, support, batches):
    q = "우리마을 도서관 전시회 일정은?"
    items = [reading("우리마을 도서관 전시회 일정은 5월이다.", "5월", support=support)]
    for i in range(3):
        other = reading("문화 산책은 7월이다.", "7월", key=f"d{i}", score=-5, support=-2)
        items.append(replace(other, document={**other.document, "title": f"행사{i}"}))
    calls = []

    def collect(config, question, docs):
        calls.append(len(docs))
        return [r for r in items if r.document in docs]

    monkeypatch.setattr(agent, "_joint_readings", collect)
    result = agent._article_readings(profile(focused_prompt=True), q, [r.document for r in items])
    assert calls == batches
    assert [r.span.document_index for r in result] == list(range(sum(batches)))


def test_multi_passage_support_stays_aligned_in_bounded_batches(monkeypatch):
    values = [
        reading(f"도시 {i}에서 전시회가 열린다.", "전시회", f"S{i}", support=i) for i in range(8)
    ]
    qa, support = Mock(), Mock()
    support.scores.side_effect = [[0, 1, 2], [3, 4, 5], [6, 7]]
    qa.propose.return_value = [[r.span] for r in values]
    monkeypatch.setattr(agent, "_load_reader", lambda *_: qa)
    monkeypatch.setattr(agent, "_load_sufficiency", lambda *_: support)
    res = agent._joint_readings(profile(top_k=8), "행사는?", [r.document for r in values])
    assert res == values
    assert [len(c.args[1]) for c in support.scores.call_args_list] == [3, 3, 2]


def test_half_precision_isolated_from_cached_full_precision(monkeypatch):
    from app.modules.core.generation import passage_sufficiency, tydi_evidence_spans

    qa = Mock(side_effect=lambda *_: Mock())
    verifier = Mock(side_effect=lambda *_: Mock())
    monkeypatch.setattr(tydi_evidence_spans, "KoreanEvidenceProposer", qa)
    monkeypatch.setattr(passage_sufficiency, "PassageSufficiency", verifier)
    agent._load_reader.cache_clear()
    agent._load_sufficiency.cache_clear()
    try:
        default = profile(device="mps")
        full_reader = agent._load_reader(default)
        full_verifier = agent._load_sufficiency("/verifier", "mps")
        half_reader = agent._load_reader(replace(default, mps_half=True))
        half_verifier = agent._load_sufficiency("/verifier", "mps", True)
        half_reader.model.half.assert_called_once_with()
        half_verifier.model.half.assert_called_once_with()
        full_reader.model.half.assert_not_called()
        full_verifier.model.half.assert_not_called()
        assert agent._load_reader(default) is full_reader
        agent._load_sufficiency("/verifier", "mps").model.half.assert_not_called()
    finally:
        agent._load_reader.cache_clear()
        agent._load_sufficiency.cache_clear()


def test_late_windows_batched_by_original_position_and_keep_thresholds(monkeypatch):
    items = [
        reading("앞 문장. " * 70 + f"행사 {i}의 장소는 제주다.", "제주", f"S{i}")
        for i in range(7)
    ]
    items[3] = replace(items[3], span=replace(items[3].span, score=4))
    qa, verifier = Mock(), Mock()
    qa.propose.return_value = [[item.span] for item in items]
    verifier.scores.side_effect = [[-2, 1, 0], [-1, -1, 2], [0], [5, 1, 3], [7]]
    monkeypatch.setattr(agent, "_load_reader", lambda *_: qa)
    monkeypatch.setattr(agent, "_load_sufficiency", lambda *_: verifier)
    docs = [item.document for item in items]
    rows = agent._joint_readings(profile(top_k=8), "행사 장소는?", docs)
    batches = [call.args[1] for call in verifier.scores.call_args_list]
    assert [len(batch) for batch in batches] == [3, 3, 1, 3, 1]
    windows = [d for batch in batches[3:] for d in batch]
    assert [d["id"] for d in windows] == ["S0", "S2", "S4", "S6"]
    assert all(d["content"].index("제주") == 245 for d in windows)
    assert [x.support for x in rows] == [4, 1, 0, -1, 2, 2, 6]
    assert [x.span for x in rows] == [x.span for x in items]
    assert all(x.document["content"].startswith("앞 문장. " * 70) for x in rows)


@pytest.mark.parametrize("bad", [[], [1, 2], [float("nan")], [float("inf")]])
@pytest.mark.parametrize("late", [False, True])
def test_invalid_verifier_output_never_admitted(monkeypatch, bad, late):
    item = reading("공지 사항. " * 70 + "대회는 제주에서 열린다.", "제주")
    qa, verifier = Mock(), Mock()
    qa.propose.return_value = [[item.span]]
    verifier.scores.side_effect = [[0], bad] if late else [bad]
    monkeypatch.setattr(agent, "_load_reader", lambda *_: qa)
    monkeypatch.setattr(agent, "_load_sufficiency", lambda *_: verifier)
    with pytest.raises(ValueError, match="sufficiency scores"):
        agent._joint_readings(profile(), "개최지는?", [item.document])


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("박람회가 열린 연도는?", "2015년"),
        ("박람회가 몇 년도에 열렸나?", "2015년"),
        ("박람회가 열린 날짜는?", "2015년 4월 10일"),
        ("박람회는 몇 년도 몇 월 며칠부터 열렸는가?", "2015년 4월 10일"),
    ],
)
def test_year_only_query_preserves_full_evidence(question, expected):
    text = "박람회는 2015년 4월 10일에 개막했다."
    r = reading(text, "2015년")
    result = resolve(question, [r], prompt(question, [r])[1], "[1] 2015년 4월 10일")
    assert result["answer"] == expected
    assert result["quote"] == text


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("초대 의장은 누구인가?", "박민수"),
        ("초대 의장의 한자 표기는 무엇인가?", "초대 박민수(朴敏洙)"),
    ],
)
def test_alternative_spelling_requires_matching_encoder_and_name_request(question, expected):
    item = reading("회의는 초대 박민수(朴敏洙)가 주관했다.", "박민수")
    result = resolve(question, [item], prompt(question, [item])[1], "[1] 초대 박민수(朴敏洙)")
    assert result["answer"] == expected
    assert result["start"] == item.document["content"].index(expected)


def test_count_and_place_name_scope():
    for question, answer, proposal, expected in [
        ("지역의 총 인구는?", "3만 명(2018년 기준)", "3만 명", "3만"),
        ("지역의 기준 인구는?", "3만 명(2018년 기준)", "3만 명", "3만 명(2018년 기준)"),
        ("가장 큰 호수는?", "빅토리아 호수", "빅토리아 호수", "빅토리아"),
        ("호수의 정식 명칭은?", "빅토리아 호수", "빅토리아 호수", "빅토리아 호수"),
    ]:
        item = reading("문서에 따르면 " + answer + "이다.", proposal)
        result = resolve(question, [item], prompt(question, [item])[1], "[1] " + answer)
        assert result["answer"] == expected
        assert answer in result["quote"]


@pytest.mark.parametrize(
    ("title", "count", "complete"),
    [("중앙공원", "세", True), ("다른공원", "세", False), ("중앙공원", "두", False)],
)
def test_composition_requires_agreement_on_subject_count_and_unit(title, count, complete):
    first = reading("세 개의 큰 정원 및 여러 작은 정원으로 구성된다.", "세 개의")
    next_item = reading(f"{count} 정원으로 이루어졌다.", f"{count} 정원", "S2")
    first = replace(first, document={**first.document, "title": "중앙공원"})
    next_item = replace(next_item, document={**next_item.document, "title": title})
    q = "중앙공원은 몇 개의 정원으로 구성되어 있나?"
    refs = prompt(q, [first, next_item])[1]
    result = resolve(q, [first, next_item], refs, f"[2] {count} 정원")
    if complete:
        assert result["source_id"] == "S1"
        assert result["answer"] == "세 개의 큰 정원 및 여러 작은 정원"
    else:
        assert result["source_id"] == "S2"
        assert result["answer"] == f"{count} 정원"
