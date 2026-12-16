"""Tie an answer to the subject, event and scope of the statement that contains it."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .korean_adjudication import _sentences
from .korean_fact_scope import distance_bound
from .korean_question_constraints import category_only

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row

_EVENT = re.compile(
    r"^([가-힣]{2,12}?(?: [가-힣]{1,12}?){0,6}?)(?:은|는|이|가|의)?\s+"
    r"(?:(?:언제|몇\s*년(?:도)?에?)\s*)?(태어|출생|사망|서거|별세)"
)
_DATE = r"\d{3,4}년(?:\s*\d{1,2}월(?:\s*\d{1,2}일)?)?"
_LIFESPAN = re.compile(
    r"^\s*([가-힣 ]{2,56})\s*\((?:[^()\d\n]|\([^()\d\n]{1,32}\)){0,80}?"
    rf"({_DATE}|[?？])\s*[~∼–-]\s*({_DATE})\)"
)
_NEGATED = re.compile(r"아니|아닌|못했|않았|오보|부인했|허위|가설|미확인|정정|추정")


def biographical_date(question: str, title: str, row: Row) -> int:
    """Positive for a named life event, negative for another person or the wrong endpoint."""
    event = _EVENT.match(question)
    if not event or not re.search(r"언제|몇\s*년|날짜|사망일|출생일|연도", question):
        return 0
    date = row["answer"]
    if not re.fullmatch(_DATE, date):
        return 0
    name, action = event.groups()
    quote = row["quote"]
    at = row["start"] - row["quote_start"]
    born = action in {"태어", "출생"}
    pair = _LIFESPAN.match(quote)
    if pair and pair.start(2) <= at < pair.end(3):
        owner = pair[1].strip()
        if owner != name and (owner != title or not owner.startswith(name + " ")):
            return -1
        endpoint = 2 if born else 3
        if at != pair.start(endpoint) or not pair[endpoint].startswith(date):
            return -1
        if _NEGATED.search(quote):
            return 0
        return 2 if owner == name else 0
    # An article about one person may explicitly date someone else's death.
    if _NEGATED.search(quote) or len(re.findall(r"\d{3,4}년", quote)) != 1:
        return 0
    verb = r"태어|출생" if born else r"사망|서거|별세"
    linked = re.search(r"(?<![가-힣])" + re.escape(name) + rf"[이가은는]\s*(?:{verb})", quote)
    return int(
        bool(
            linked
            and 0 < linked.start() - at <= 36
            and not re.search(r"[,;.!?\n]", quote[at : linked.start()])
        )
    )


def direct_definition(question: str, item: Reading) -> Row | None:
    """Include a matching definition immediately before its named subject."""
    span = item.span
    if item.support <= 0 or span.score < 4 or span.answer in question:
        return None
    if not re.fullmatch(r"[가-힣]{2,20}", span.answer) or not re.search(
        r"무엇|무슨|어떤", question
    ):
        return None
    body = item.document["content"]
    if not 12 <= span.start <= 240 or not re.match(r"\s+자체(?:에|는|가|의)", body[span.end :]):
        return None
    lead = body[: span.start].strip()
    if not lead.endswith("이다.") or re.search(r"[.?!\n]", lead[:-1]):
        return None
    given = lead[:-3]
    if len(given.split()) < 4 or not question.startswith(given):
        return None
    if not re.fullmatch(
        r"(?:은|는|이|가)?\s*(?:무엇|무슨)(?:인가요?|일까|입니까)?[?？]?",
        question[len(given) :].strip(),
    ):
        return None
    return {**vars(span), "quote_start": 0, "quote": body[: span.quote_end]}


def _explicit_end(question: str, item: Reading) -> bool:
    """The second year of an explicit interval can support an end date."""
    span = item.span
    return bool(
        item.document["title"]
        and item.document["title"] in question
        and re.fullmatch(r"(?:기원[전후]\s*)?\d{2,4}년", span.answer)
        and re.search(r"종료|끝나|끝났|언제까지", question)
        and not re.search(r"시작|개시|기간|부터", question)
        and span.score > 8
        and span.quote.count(span.answer) == 1
        and re.search(
            r"(?:기원[전후]\s*)?\d{2,4}년부터\s*"
            + re.escape(span.answer)
            + r"[^.!?。\n]{0,55}까지",
            span.quote,
        )
        and any(
            s.start < span.start and s.end == span.end and s.score > 4 and "부터" in s.answer
            for s in item.alternatives
        )
    )


def repeat_priority(question: str, item: Reading) -> int:
    """Prefer a direct designation or a single time over incidental mentions of the same value."""
    span = item.span
    title = item.document["title"]
    if not title or span.score < 8 or item.support <= 0:
        return 0
    answer, quote = span.answer, span.quote
    if quote.count(answer) != 1 or _NEGATED.search(quote):
        return 0
    event = _EVENT.match(question)
    if event and title in {event[1] + " 주니어", event[1] + " 시니어"}:
        # A shortened name alone is ambiguous. Require agreement across
        # separate statements of the same article before preferring its lead.
        life = _LIFESPAN.match(quote)
        if (
            life
            and life[1].strip() == title
            and life[2 if event[2] in {"태어", "출생"} else 3] == answer
        ):
            return 1
    if title not in question:
        return 0
    if _explicit_end(question, item):
        return 1
    if re.fullmatch(r"제\s*\d+호", answer) and re.search(r"몇\s*호", question):
        label = quote.partition(answer)[0].strip()
        if (
            len(label) >= 2
            and label in question
            and re.match(r"(?:로|으로)\s*지정", quote.partition(answer)[2])
        ):
            return 1
    if re.fullmatch(_DATE, answer) and re.search(r"언제|어느\s*해|연도", question):
        if len(re.findall(r"\d{3,4}년", quote)) == 1 and any(
            word in quote
            for word in re.findall(r"데뷔|발표|개최|출시|설립|완공|창립|개장|출범|개관", question)
        ):
            return 1
    return 0


def different_designator(question: str, quote: str) -> bool:
    """Reject explicit substitutions such as the same material paired with a different standard."""
    if re.search(r"또는|각각|비교|차이|대체|대신|다른|변경|전환|바꾼", question):
        return False
    for qualifier, code in re.findall(r"([가-힣]{2,12})\s+([A-Z]{2,12})(?![A-Za-z0-9])", question):
        if qualifier.endswith(
            ("은", "는", "된", "한", "의", "도", "을", "를", "과", "와", "에", "서")
        ):
            continue
        if re.search(r"(?<![A-Za-z0-9])" + code + r"(?![A-Za-z0-9])", quote):
            continue
        if re.search(r"(?<![가-힣])" + qualifier + r"\s+[A-Z]{2,12}(?![A-Za-z0-9])", quote):
            return True
    return False


def named_heading(question: str, item: Reading) -> Row | None:
    """Keep a qualified model name when the title and two high scoring readings agree."""
    title = item.document["title"]
    span = item.span
    if not re.search(r"이름|제품명|명칭|모델명", question) or re.search(
        r"영문|영어|약자|부품|후속|이전|전작|별칭|별명|기존", question
    ):
        return None
    if item.support < 2 or span.score < 12 or title == span.answer or title in question:
        return None
    if not re.search(r"[A-Za-z]\d|\d[A-Za-z]", span.answer) or not title.endswith(
        " " + span.answer
    ):
        return None
    brand = title[: -len(span.answer)].strip()
    if len(brand) < 2 or not question.startswith(brand) or not span.quote.startswith(title + "("):
        return None
    # A name lookup with another attribute (for example a maker or
    # component of the model) cannot be resolved from the heading.
    suffix = question[len(brand) :]
    if not re.fullmatch(
        r"(?:의)?\s+(?:\d+세대\s+)?[A-Z]{2,}(?:의)?\s*(?:이름|제품명|명칭|모델명)"
        r"(?:은|는|이|가)?\s*(?:무엇|뭐)?(?:인가요?|입니까)?[?？]?",
        suffix.rstrip(),
    ):
        return None
    if _NEGATED.search(span.quote) or not re.search(r"브랜드|제품명|모델명|이름|명칭", span.quote):
        return None
    terms = re.findall(r"(?<!\d)\d+세대|(?<![A-Za-z])[A-Z]{2,}(?![A-Za-z])", question)
    if not terms or not all(
        re.search(r"(?<![A-Za-z0-9])" + term + r"(?![A-Za-z0-9])", span.quote) for term in terms
    ):
        return None
    for alt in item.alternatives:
        if alt.answer == title and alt.end == span.end and alt.score >= span.score - 1:
            return vars(alt)
    return None


_DATE_TIME = re.compile(
    r"((?:\d{3,4}년\s*)?(?:\d{1,2}월\s*)?\d{1,2}일)"
    r"\s*(?:오전|오후|낮|밤|오전 중|저녁)?\s*\d{1,2}시(?:\s*\d{1,2}분)?"
)
_COUNT_NOUN = re.compile(r"(\d+(?:,\d{3})*(?:만|억)?\s*(?:개|명|곳|건|종|대))\s+([가-힣]{2,12})")


def _joint_attribution(question: str, item: Reading, row: Row) -> Row | None:
    """A joint action must name both actors, even when the same object recurs later."""
    pair = re.match(r"^([가-힣]{2,12})[와과]\s+([가-힣]{2,12})[은는이가]\s+", question)
    if (
        not pair
        or pair[1] == pair[2]
        or all(w in row["quote"] for w in pair.groups())
        or re.search(r"\d|각각|이전|이후|올해|작년|최근|처음|마지막|비교|차이|아닌", question)
        or not re.fullmatch(r"[가-힣A-Za-z]{2,16}(?: [가-힣A-Za-z]{1,16}){0,4}", row["answer"])
    ):
        return None
    anchors = re.findall(
        r"우승|승리|진출|수상|발표|설립|창립|발명|개발|제작|집필|창업", question[pair.end() :]
    )
    if not anchors:
        return None
    found = []
    for left, text in _sentences(item.document["content"][:3600]):
        if text.count(row["answer"]) != 1 or len(text) > 300 or _NEGATED.search(text):
            continue
        before, _, _ = text.partition(row["answer"])
        if (
            all(
                re.search(r"(?<!\w)" + person + r"[은는이가과와]?\s", before)
                for person in pair.groups()
            )
            and re.search(r"협력|함께|합작|공동|힘을\s*합|협업", before)
            and all(anchor in text for anchor in anchors)
            and not re.search(r"실패|무관|각각|반면|취소|않은|못한", text)
        ):
            a = left + len(before)
            found.append(
                {
                    **row,
                    "start": a,
                    "end": a + len(row["answer"]),
                    "quote": text,
                    "quote_start": left,
                    "quote_end": left + len(text),
                }
            )
    return found[0] if len(found) == 1 else None


def _upper_bound(question: str, item: Reading, row: Row) -> Row | None:
    """Prefer a range that explicitly establishes the requested maximum distance."""
    metric = distance_bound(question, row["answer"])
    if not metric or not metric[1] or re.search(r"\d|최소|이전|제외|비교|평균", question):
        return None
    candidates = []
    for s in item.alternatives:
        interval = re.fullmatch(r"(\d{1,7})\s*[~∼–]\s*(\d{1,7})\s*[^\d\s]+", s.answer)
        if (
            interval
            and int(interval[1]) < int(interval[2])
            and s.answer[interval.start(2) :] == row["answer"]
            and s.score > 4
            and not _NEGATED.search(s.quote)
            and not re.search(r"초과|이상|미만|예외|예상|연장", s.quote)
            and any(
                term in s.quote for term in re.findall(r"(?=([가-힣]{3}))", question[: metric[2]])
            )
        ):
            candidates.append(
                {**vars(s), "start": s.end - len(row["answer"]), "answer": row["answer"]}
            )
    return candidates[0] if len(candidates) == 1 else None


def attributed_repeat(question: str, item: Reading, row: Row) -> Row | None:
    """Keep both statements when an immediate repetition names the owner of a claim."""
    answer = row["answer"]
    proposal = item.span
    if item.support > 1 and (joint := _joint_attribution(question, item, row)):
        return joint
    if item.support > 1 and (bound := _upper_bound(question, item, row)):
        return bound
    if (
        item.support > 2
        and proposal.score > 8
        and answer == proposal.answer
        and (
            action := re.search(
                r"(?:실시|수행|집행|진행|담당)한\s*(?:기관|단체|회사|업체|법인)", question
            )
        )
        and not re.search(r"주최|의뢰|발주|선정한|제외|비교|\d", question)
        and re.fullmatch(r"[가-힣A-Za-z]{3,20}", answer)
    ):
        # A name in a facility title is weaker than an explicit appointment.
        assignments = []
        for left, text in _sentences(item.document["content"][:3600]):
            if (
                text.count(answer) == 1
                and len(text) <= 300
                and not _NEGATED.search(text)
                and re.search(
                    re.escape(answer)
                    + r"[을를]\s*(?:수행|담당|집행)\s*(?:기관|업체|단체)(?:으)?로\s*(?:선정|지정|위촉)",
                    text,
                )
                and not re.search(r"철회|취소|사양|거절|예정|계획", text)
                and any(
                    w in text
                    for w in re.findall(r"(?=([가-힣]{2}))", question[: action.start()])
                    if w not in {"하는", "위한", "시설", "위해", "일반"}
                )
            ):
                start = left + text.index(answer)
                assignments.append(
                    {
                        **row,
                        "start": start,
                        "end": start + len(answer),
                        "quote_start": left,
                        "quote_end": left + len(text),
                        "quote": text,
                    }
                )
        if len(assignments) == 1:
            return assignments[0]
    if (
        item.support > 2
        and proposal.score > 8
        and proposal.answer == answer
        and re.fullmatch(r"\d{4}년", answer)
        and proposal.quote.endswith(answer + "이다.")
        and re.search(r"언제|해는|몇\s*년|연도", question)
        and not re.search(r"비교|이전|이후|다음|지난|올해|[0-9]", question)
    ):
        # A year can close one sentence while the next names the event.
        rest = item.document["content"][proposal.quote_end : proposal.quote_end + 180]
        event = re.match(r"[ \t]+[^.!?。\n]{3,155}(?:면서부터|때문이|시작이었)다[.]", rest)
        if event and not re.search(r"\d+년|아닌|정정|거짓|반면|않았|예상", event[0]):
            terms = {w for w in re.findall(r"[가-힣]{3,}", question) if w in event[0]}
            if len(terms) >= 2 and any(w not in row["quote"] for w in terms):
                return {
                    **vars(proposal),
                    "quote": proposal.quote + event[0],
                    "quote_end": proposal.quote_end + event.end(),
                }
    if (
        item.support > 2
        and proposal.score > 8
        and proposal.answer == answer
        and len(answer) >= 2
        and proposal.quote.startswith((answer + "은 ", answer + "는 "))
        and proposal.quote.endswith("다.")
        and not re.search(r"아닌|제외|각각|정정|다른|[0-9]", question)
    ):
        # A demonstrative can carry the predicate into the next sentence.
        # Preserve a contiguous citation only if the class and exact predicate agree.
        body = item.document["content"]
        tail = body[proposal.quote_end : proposal.quote_end + 200]
        follow = re.match(r"[ \t]+(?:이|그)\s+([가-힣]{2,10})[은는]\s+[^.!?。\n]{2,160}다[.]", tail)
        if follow and follow[1] in proposal.quote[len(answer) :] and answer not in follow[0]:
            evidence = proposal.quote + follow[0]
            phrases = re.findall(r"(?=([가-힣]{2,10}\s+[가-힣]{1,10}\s+[가-힣]{2,10}))", question)
            if (
                not _NEGATED.search(evidence)
                and any(len(p) >= 8 and p in follow[0] and p not in row["quote"] for p in phrases)
                and not re.search(r"반면|그러나|다른|거짓|취소", evidence)
            ):
                return {
                    **vars(proposal),
                    "quote": evidence,
                    "quote_end": proposal.quote_end + follow.end(),
                }
    if (
        item.support <= 1
        or proposal.score <= 4
        or proposal.start != row["start"]
        or answer != proposal.answer
        or not re.fullmatch(r"[가-힣A-Za-z]{4,20}", answer)
        or len(proposal.quote) > 420
        or proposal.quote.count(answer) != 2
        or re.search(r"다른|각각|이전|이후|비교|[0-9]", question)
        or _NEGATED.search(proposal.quote)
        or re.search(r"반면|정정|취소|그러나|다른|거짓|의혹", proposal.quote)
    ):
        return None
    owner = re.findall(r"(?<!\w)([가-힣A-Za-z]{3,14})의\s+", question)
    before = item.document["content"][proposal.quote_start : row["start"]]
    if (
        len(owner) != 1
        or owner[0] in before
        or owner[0] in answer
        or re.search(
            r"\w{2,}의\s*$|\w+(?:상사|은행|회사|법인|공사|그룹|협회|재단)[은는이가]\s", before
        )
    ):
        return None
    after = item.document["content"][row["end"] : proposal.quote_end]
    link = re.match(
        r"[을를]\s+[^.!?。\n]{1,60}다\.\s*"
        + re.escape(owner[0])
        + r"의\s+("
        + re.escape(answer)
        + r")[은는이가]",
        after,
    )
    if not link:
        return None
    start = row["end"] + link.start(1)
    return {
        **row,
        "start": start,
        "end": start + len(answer),
        "quote": proposal.quote,
        "quote_start": proposal.quote_start,
        "quote_end": proposal.quote_end,
    }


def _date_source(chosen: Row, readings: list[Reading]) -> Reading | None:
    """Require the original source to attest the exact date before seeking corroboration."""
    source = next((x for x in readings if x.document["id"] == chosen["source_id"]), None)
    if not source or source.span.score < 8 or source.span.answer != chosen["answer"]:
        return None
    return source


def named_death_record(
    question: str, chosen: Row, readings: list[Reading]
) -> tuple[Reading, Row] | None:
    """A question mark for an unknown birth date can split the named life record."""
    person = re.fullmatch(
        r"([가-힣 ]{2,40}?)(?:의)?\s+(?:사망일|사망\s*연도|별세일)[은는이가]?\s*(?:언제(?:인가요?|입니까)?)?[?？]?",
        question.strip(),
    )
    if not person or not re.fullmatch(_DATE, chosen["answer"]):
        return None
    title = person[1]
    source = _date_source(chosen, readings)
    if not source or source.document["title"] != title or source.support <= 0:
        return None
    matches = []
    for x in readings:
        if x is source or x.document["title"] != title or x.support < 2:
            continue
        body = x.document["content"]
        record = _LIFESPAN.match(body)
        if not record or record[1].strip() != title or record[2] not in {"?", "？"}:
            continue
        if record[3] != chosen["answer"]:
            return None
        stop = re.match(r"[은는이가]\s+[^.?!。\n]{1,140}[.。]", body[record.end() :])
        if not stop:
            continue
        end = record.end() + stop.end()
        if _NEGATED.search(body[:end]):
            continue
        matches.append(
            (
                x,
                {
                    **vars(x.span),
                    "answer": record[3],
                    "start": record.start(3),
                    "end": record.end(3),
                    "quote_start": 0,
                    "quote_end": end,
                    "quote": body[:end],
                },
            )
        )
    return matches[0] if len(matches) == 1 else None


def named_birth_record(
    question: str, chosen: Row, readings: list[Reading]
) -> tuple[Reading, Row] | None:
    """Prefer a full-name entry only when another passage attests the same birth date."""
    born = re.match(r"^([가-힣 ]{2,40}?)(?:의)?\s+(?:생일|생년월일|출생일)", question)
    if (
        not born
        or not re.fullmatch(r"\d{4}년\s*\d{1,2}월\s*\d{1,2}일", chosen["answer"])
        or re.search(r"음력|양력|기념|같은|비교|각각", question)
        or not re.search(r"태어|출생", chosen["quote"])
    ):
        return None
    origin = _date_source(chosen, readings)
    if not origin or origin.support < 2:
        return None
    matches = []
    for item in readings:
        if (
            item is origin
            or item.document["title"] != origin.document["title"]
            or item.support < 2
            or item.span.score < 8
        ):
            continue
        for span in (item.span, *item.alternatives):
            if span.answer != chosen["answer"] or span.score < item.span.score - 2:
                continue
            life = _LIFESPAN.match(span.quote)
            if (
                life
                and life[1].strip() == born[1].strip()
                and life[2] == span.answer
                and life.start(2) == span.start - span.quote_start
                and not _NEGATED.search(span.quote)
            ):
                matches.append((item, dict(vars(span))))
    return matches[0] if len(matches) == 1 else None


def _business_address(question: str, item: Reading, selected: Row) -> Row | None:
    """Require a confirmed street address in the same headquarters statement."""
    answer = selected["answer"]
    start = selected["start"]
    if (
        item.support > 2
        and item.span.score > 8
        and item.span.answer == answer
        and item.span.start == start
        and answer.endswith(("구", "시", "군"))
        and re.search(r"본(?:사|점)(?:는|은|가|이)?\s*(?:어디|주소)", question)
        and not re.search(
            r"이전|계획|예정|옛|과거|자택|주거|거주|살고|사택|어느\s*(?:도시|구|시)|시군구",
            question,
        )
        and not re.search(
            r"자택|주거|거주|사택|개인 주소|아니|아닌|옮길|계획|예정|이전", selected["quote"]
        )
        and re.search(
            r"본(?:사|점)(?:는|은|가|이|[:：])\s*$",
            selected["quote"][: start - selected["quote_start"]],
        )
    ):
        roads = []
        for alt in item.alternatives:
            if (
                alt.start == start
                and alt.end <= selected["quote_end"]
                and alt.score >= item.span.score - 2
                and re.fullmatch(
                    re.escape(answer) + r"\s+[가-힣0-9·]{2,20}(?:로|길)\s+\d{1,5}(?:-\d{1,4})?",
                    alt.answer,
                )
                and re.match(
                    r"(?:\s*\(|에|이(?:다|며|고)|[.。](?:\s|$)|$)",
                    item.document["content"][alt.end :],
                )
            ):
                roads.append(alt)
        if len(roads) == 1:
            return {**selected, "answer": roads[0].answer, "end": roads[0].end}
    return None


def _verified_count(question: str, item: Reading, row: Row) -> Row | None:
    """Keep the number and unit together when a repeated noun names the measured thing."""
    a, b = row["start"], row["end"]
    answer = row["answer"]
    if item.support <= 0 or re.search(
        r"각각|합계|더하|단위별|차이|전후|몇\s*(?:배|%|퍼센트)", question
    ):
        return None
    candidates = (item.span, *item.alternatives)
    count = re.fullmatch(r"(\d[\d,]*(개|명|곳|건|종|대))\s+([가-힣]{2,14})", answer)
    if (
        count
        and re.search(re.escape(count[3]) + r"(?:은|는|가|이)\s*몇\s*" + count[2], question)
        and any(s.start == a and s.end == a + count.end(1) and s.score > 4 for s in candidates)
    ):
        return {**row, "answer": count[1], "end": a + count.end(1)}
    # A quoted table may distinguish one side from both sides of the very
    # same comparison. The question must state the asymmetry explicitly.
    if (
        not re.search(r"없는\s*쪽과\s*있는\s*쪽|있는\s*쪽과\s*없는\s*쪽|한쪽에만|한쪽만", question)
        or not re.search(r"몇\s*명|사람의\s*수|인원|수는", question)
        or re.search(r"양쪽|두\s*쪽|모두|제외|아닌", question)
        or item.support < 2
        or item.span.answer != answer
        or item.span.start != a
    ):
        return None
    pair = re.search(
        r"양쪽\s+([가-힣 ]{2,30}?(?:경우|사람|인원))(?:는|은)\s*([\d,]+명),\s*한쪽\s+\1(?:는|은)\s*([\d,]+명)",
        row["quote"],
    )
    if (
        pair
        and row["quote_start"] + pair.start(2) == a
        and row["quote_start"] + pair.end(2) == b
        and row["quote"].count("한쪽") == 1
        and not re.search(r"정정|철회|오보|아닌", row["quote"])
    ):
        left, right = row["quote_start"] + pair.start(3), row["quote_start"] + pair.end(3)
        if any(s.start == left and s.end == right and s.score > 8 for s in item.alternatives):
            return {**row, "answer": pair[3], "start": left, "end": right}
    return None


def _quoted_person(question: str, item: Reading, row: Row) -> Row | None:
    """Follow a high-confidence introduction when a later mention adds an honorific."""
    span = item.span
    name, body = span.answer, item.document["content"]
    if (
        item.support < 2
        or span.score < 12
        or not re.fullmatch(r"[가-힣]{2,12}", name)
        or not re.search(r"사람은|인물은|누구|이름은", question)
        or re.search(r"관계|호칭|할아버지|할머니|아버지|어머니|부인|별명|예명|가명", question)
        or span.start <= 0
        or span.end >= row["start"]
        or body.count(row["answer"]) != 1
        or re.search(r"\d|이전|이후|전임|후임|다른|각각|모두", question)
        or _NEGATED.search(span.quote + row["quote"])
    ):
        return None
    honorific = re.fullmatch(re.escape(name) + r"\s+(씨|님|할아버지|할머니)", row["answer"])
    if not honorific or (body[span.start - 1], body[span.end]) not in {
        ("‘", "’"),
        ("“", "”"),
        ("'", "'"),
    }:
        return None
    intro = body[span.start - 1 : span.end + 1] + " " + honorific[1]
    if body.count(intro) != 1 or intro not in span.quote:
        return None
    if not any(
        s.start == span.start - 1 and s.answer == intro and s.score > 4 for s in item.alternatives
    ):
        return None
    if not any(
        s.start == row["start"] and s.end == row["end"] and s.score > 4 for s in item.alternatives
    ):
        return None
    return dict(vars(span))


def graduation_record(question: str, item: Reading) -> Row | None:
    """Prefer a completed qualification over a job title in a named person's biography."""
    request = re.fullmatch(
        r"([가-힣]{2,12}?)(?:의|은|는)?\s+학력(?:은|이)?\s*(?:무엇(?:인가요?|입니까)?)?[?？]?",
        question.strip(),
    )
    span = item.span
    if (
        not request
        or item.support <= 2
        or span.score <= 8
        or not re.fullmatch(r"[가-힣]{2,20}(?:대학교|대학|고등학교|중학교|초등학교)", span.answer)
        or not re.fullmatch(
            re.escape(request[1]) + r"(?:\s*\([^()\n]{1,30}\))?", item.document["title"]
        )
        or _NEGATED.search(span.quote)
        or re.search(
            r"예정|취소|의혹|중퇴|제적|가정|못|않|거짓|허위|사칭|논란|부인|희망|싶|계획|나면|바람|소문",
            span.quote,
        )
    ):
        return None
    # An omitted subject is only unambiguous at the start of the article passage.
    prefix = item.document["content"][: span.start].strip()
    if prefix and not re.fullmatch(re.escape(request[1]) + r"[은는이가]", prefix):
        return None
    for alt in item.alternatives:
        if (
            alt.start == span.start
            and alt.score > 4
            and alt.end <= span.quote_end
            and re.fullmatch(re.escape(span.answer) + r"[을를]\s*졸업", alt.answer)
            and re.match(
                r"(?:했다|하였다|하고|했으며|한\s+후)(?:[.,\s]|$)",
                item.document["content"][alt.end :],
            )
        ):
            return {**vars(span), "answer": alt.answer, "end": alt.end}
    return None


def predicate_span(question: str, item: Reading, selected: Row) -> Row:
    """Keep the subject of a winning predicate and the complement of a purpose phrase."""
    answer = selected["answer"]
    start, end = selected["start"], selected["end"]
    if item.support <= 0:
        return selected
    # A policy may aim to promote an activity, not just the object of the activity.
    if (
        re.search(r"활성화|촉진|장려|확대", question)
        and re.search(r"무엇|것은|대상", question)
        and not re.search(r"누가|어느|주체|아닌|제외", question)
        and selected["answer"] == item.span.answer
        and item.span.score > 4
    ):
        for alt in item.alternatives:
            if (
                alt.score > 4
                and selected["quote_start"]
                <= alt.start
                <= start
                < end
                < alt.end
                <= selected["quote_end"]
                and re.fullmatch(
                    r"[가-힣]{2,10}의\s+"
                    + re.escape(answer)
                    + r"\s+(?:창출|확대|개발|생산|수출|투자|확보|공급|이용)",
                    alt.answer,
                )
                and re.match(
                    r"[을를]\s*(?:촉진|장려|활성화|확대)하기\s*위",
                    item.document["content"][alt.end :],
                )
            ):
                return {**selected, "start": alt.start, "end": alt.end, "answer": alt.answer}
    # A sentence can chain several causes. Prefer the actor and action
    # directly modifying the named event to an earlier background clause.
    event = re.match(r"^([\w ]{2,32}?)[이가]\s+(?:일어난|발생한|생긴)\s+(?:이유|원인)", question)
    if (
        event
        and item.support > 2
        and item.span.score > 8
        and re.fullmatch(r"[가-힣]{2,12}(?: [가-힣]{1,12})?", item.span.answer)
        and (
            answer == item.span.answer
            or answer.endswith(("해", "하여", "돼", "되어", "면서", "하자"))
        )
        and not _NEGATED.search(selected["quote"])
        and selected["quote"].count(event[1]) == 1
        and not re.search(r"추측|간접|배경|여러|모든|근본|아닌|사례", question)
        and start <= item.span.start < selected["quote_end"]
        and not re.search(
            r"[.!?。\n]|반면|그러나", item.document["content"][start : item.span.start]
        )
    ):
        for span in item.alternatives:
            if (
                span.start == item.span.start
                and span.end <= selected["quote_end"]
                and span.score > 8
                and re.fullmatch(
                    re.escape(item.span.answer)
                    + r"(?:\([^()\n]{1,20}\))?[이가]\s+[가-힣]{2,12}하여",
                    span.answer,
                )
                and re.match(
                    r"\s+(?:일으킨|초래한|유발한)\s+"
                    + re.escape(event[1])
                    + r"(?=[ 은는이가을를에의,.])",
                    selected["quote"][span.end - selected["quote_start"] :],
                )
            ):
                return {**selected, "answer": span.answer, "start": span.start, "end": span.end}
    if (
        re.search(r"(?:목적|목표)(?:은|는|이|가|[?？])", question)
        and not re.search(r"이유|결과|문장|인용|누가", question)
        and (purpose := re.fullmatch(r"(.{4,100}고자)\s+(?:했다|하였다|한다)", answer))
        and not re.search(r"아니|않|실패|포기|반면|[,.!?。]", answer)
    ):
        if any(
            s.start == start and s.end == start + purpose.end(1) and s.score > 4
            for s in (item.span, *item.alternatives)
        ):
            return {**selected, "answer": purpose[1], "end": start + purpose.end(1)}

    if answer == item.span.answer and start == item.span.start:
        if record := graduation_record(question, item):
            return record

    if (
        answer.endswith(" 주도")
        and re.search(r"승리국|승리한\s*(?:나라|팀|동맹)|우승팀", question)
        and not re.search(r"이끈|주도|지도|누가|대표|아닌|제외", question)
    ):
        tail = selected["quote"][end - selected["quote_start"] :]
        winner = re.match(r"의\s+([\w ]{2,32}?)(?:이|가)\s*(?:승리|우승)(?:하|한|했|을)", tail)
        if winner and not re.search(
            r"취소|허위|아니|부인|못했|않|정정|오보|무효|부정", selected["quote"]
        ):
            a, b = end + winner.start(1), end + winner.end(1)
            for span in (item.span, *item.alternatives):
                if (
                    span.score > 4
                    and span.end == b
                    and (
                        span.start == a
                        or (
                            span.start == start
                            and winner[1].endswith(("동맹", "연합", "연맹", "팀", "선수단"))
                        )
                    )
                ):
                    return {**selected, "start": a, "end": b, "answer": winner[1]}
    if (
        item.support > 2
        and item.span.score > 8
        and item.span.answer == answer
        and item.span.start == start
        and answer.endswith(("대학교", "대학"))
        and re.search(r"졸업한\s*(?:대학|학교)|나온\s*(?:대학|학교)|출신\s*대학|학력", question)
        and not re.search(r"학교명만|대학명만|편입|입학|중퇴|수료", question)
        and not re.search(r"중퇴|졸업하지|제적|졸업\s*(?:예정|취소)|미졸업", selected["quote"])
    ):
        for alt in item.alternatives:
            if (
                alt.start == start
                and alt.end <= selected["quote_end"]
                and alt.score >= item.span.score - 2
                and re.fullmatch(re.escape(answer) + r"\s+[가-힣]{1,10}(?:대학|대학원)", alt.answer)
                and re.match(
                    r"(?:\([^()\n]{1,85}\))?[을를]\s*졸업(?:했|한|하였|하고|함)",
                    item.document["content"][alt.end : selected["quote_end"]],
                )
            ):
                return {**selected, "end": alt.end, "answer": alt.answer}
    return selected


_PUBLIC_OFFICE = re.compile(r"본사|본부|시청|군청|구청|도서관|박물관|미술관")
_ROAD_NUMBER = re.compile(r"\s+[가-힣0-9·]{2,20}(?:대로|로|길)\s+\d{1,5}(?:-\d{1,5})?")


def office_address(question: str, item: Reading, selected: Row) -> Row | None:
    """Keep an attested street number with the district for an explicit office location."""
    office = _PUBLIC_OFFICE.search(question)
    span = item.span
    if (
        not office
        or not re.search(r"어디|주소|소재지|위치", question)
        or re.search(r"도시|지역|어느\s*[도시구군]|이전|예전|과거|옛|계획|집주소|거주", question)
        or item.support <= 2
        or span.score <= 8
        or span.start != selected["start"]
        or span.end != selected["end"]
        or not re.fullmatch(r"(?:[가-힣]{2,10}\s+){1,3}[가-힣]{1,10}[구시군읍면]", span.answer)
    ):
        return None
    quote = selected["quote"]
    at = span.start - selected["quote_start"]
    if not re.search(office[0] + r"(?:의\s*주소)?[은는이가]\s*$", quote[:at]):
        return None
    if re.search(r"아니|옮기|옮겼|이전|예정|이사|계획|자택|거주|아파트|정정|취소|오보", quote):
        return None
    tail = quote[span.end - selected["quote_start"] :]
    road = _ROAD_NUMBER.match(tail)
    if not road or not re.match(
        r"\s*(?:\([^()\n]{1,48}\))?에\s*(?:위치|있|자리)", tail[road.end() :]
    ):
        return None
    for alt in item.alternatives:
        if (
            alt.start == span.start
            and alt.end == span.end + road.end()
            and alt.score >= span.score - 2
        ):
            return {**selected, "answer": alt.answer, "end": alt.end}
    return None


def statement_scope(question: str, item: Reading, selected: Row) -> Row:
    """Keep modal and time qualifiers unless the request has already fixed their meaning."""
    answer = selected["answer"]
    start = selected["start"]
    if item.support <= 0:
        return selected
    if address := office_address(question, item, selected):
        return address
    if (
        re.search(r"(?:보직|직책|관직)(?:은|이|[?？])", question)
        and not re.search(r"한글|표기|발음|약칭|사람|누구", question)
        and re.fullmatch(r"[가-힣 ]{3,24}", answer)
        and item.span.start == start
        and item.span.score > 8
        and re.search(
            r"(?:직책|보직|관직)[은이]\s*$", selected["quote"][: start - selected["quote_start"]]
        )
    ):
        for other in item.alternatives:
            if (
                other.start == start
                and other.end <= selected["quote_end"]
                and other.score > 8
                and re.fullmatch(re.escape(answer) + r"\([一-龥]{2,10}\)", other.answer)
            ):
                return {**selected, "end": other.end, "answer": other.answer}
    # A return flight can explicitly identify the destination as the point of departure.
    origin = re.search(r"(?<!\w)([가-힣]{2,14}(?:공항|터미널|정류장|역))에서\s*출발", question)
    if (
        origin
        and re.search(r"도착지|종착지", question)
        and re.fullmatch(r"출발지(?:로|에)\s*(?:되)?돌아(?:오는|온다|온|간다|가는)", answer)
        and selected["quote"].count(origin[1]) == 1
        and not re.search(r"일부|제외|불시착|변경|경유|않|아니|취소", selected["quote"])
    ):
        before = selected["quote"][: start - selected["quote_start"]]
        source = re.search(
            r"(?<!\w)"
            + origin[1]
            + r"(?:,\s*[가-힣]{2,16})*에서\s*(?:각각\s*)?출발해\s*(?:모두\s*)?$",
            before,
        )
        if source:
            a = selected["quote_start"] + source.start()
            return {**selected, "start": a, "end": a + len(origin[1]), "answer": origin[1]}
    # A region and its local office must refer to the same source mention.
    if (
        re.search(r"(?:어느\s*도시|도시(?:는|가|의 이름은)\s*(?:어디|무엇|[?？]))", question)
        and item.span.score > 8
        and item.span.start == start
        and re.fullmatch(r"[가-힣]{2,8}", item.span.answer)
        and re.fullmatch(re.escape(item.span.answer) + r"(?:센터|지사|지점|본부|공장)", answer)
        and any(
            s.start == start and s.end == selected["end"] and s.score > 4 for s in item.alternatives
        )
        and re.search(r"설립|세운|처음|위치|만들|개소|개장", question)
        and re.search(r"시[·ㆍ]도|지역별|도시별", selected["quote"])
        and any(
            name != item.span.answer
            for name in re.findall(
                r"(?<![가-힣])([가-힣]{2,4})" + re.escape(answer[len(item.span.answer) :]),
                selected["quote"],
            )
        )
        and re.search(r"(?<![가-힣])" + re.escape(answer), selected["quote"])
    ):
        return {**selected, "answer": item.span.answer, "end": item.span.end}
    # When the question fixes one particular year, preserve the currency
    # and scale without repeating an annual prefix. Never remove estimates.
    if (
        len(re.findall(r"올해|금년|지난해|작년|내년", question)) == 1
        and re.search(r"얼마|금액|규모", question)
        and not re.search(
            r"전망과|비교|차이|누적|대비|매년|평균|각각|월별|증가|감소|분기|반기|한도|몇 년|개월",
            question,
        )
        and re.fullmatch(r"연간\s+\d[\d,.]*(?:만|억|조)?\s*(?:원|엔|달러|유로|위안)", answer)
        and item.span.score > 4
        and item.span.end == selected["end"]
        and re.fullmatch(r"연간\s+", item.document["content"][start : item.span.start])
    ):
        return {**selected, "answer": item.span.answer, "start": item.span.start}
    if count := _verified_count(question, item, selected):
        return count
    if introduction := _quoted_person(question, item, selected):
        return introduction
    specific = predicate_span(question, item, selected)
    if specific is not selected:
        return specific
    if address := _business_address(question, item, selected):
        return address
    rate = re.fullmatch(r"(연|월)\s+(\d+(?:\.\d+)?%)", answer)
    if (
        rate
        and item.span.answer == answer
        and re.search(r"(?<![가-힣0-9])" + rate[1] + r"\s+[가-힣]{2,}", question)
    ):
        if not re.search(r"간격|비교|대비|각각|주기|매달|변경", question) and any(
            s.start == start + rate.start(2) and s.end == selected["end"] and s.answer == rate[2]
            for s in (item.span, *item.alternatives)
        ):
            return {**selected, "answer": rate[2], "start": start + rate.start(2)}
    if re.search(r"이유|원인|왜\s", question) and answer == item.span.answer:
        prefix = selected["quote"][: start - selected["quote_start"]]
        qualifier = re.search(
            r"(?:원인|이유)(?:은|는|이|가)\s*(보통|주로|대개|흔히|때때로)\s+$", prefix
        )
        if qualifier:
            at = selected["quote_start"] + qualifier.start(1)
            for other in item.alternatives:
                if other.start == at and other.end == selected["end"] and other.score > 4:
                    return {**selected, "start": at, "answer": other.answer}
    return selected


def asked_extent(question: str, item: Reading, selected: Row) -> int | None:
    """Return the length of an attested answer without a redundant qualifier."""
    answer = selected["answer"]
    if item.support > 0 and item.span.score > 4 and item.span.start == selected["start"]:
        # A suffix meaning "for" is redundant, but the unit itself is essential.
        period = re.fullmatch(r"(\d{1,4}\s*(?:년|개월|주|일|시간))간", answer)
        if (
            period
            and re.search(r"얼마\s*동안|얼마나\s*오래|기간[은이]|임기[는가]", question)
            and not re.search(r"최[대소]|초과|미만|이상|이하|약\s*\d|부터.*까지", question)
            and any(
                s.start == selected["start"] and s.score > 4 and s.answer == period[1]
                for s in (item.span, *item.alternatives)
            )
        ):
            return period.end(1)
        full = re.fullmatch(
            r"([가-힣]{3,4})\s+(교수|판사|검사|변호사|연구원|기자|박사|의원|감독|원장|장관|회장|위원장)",
            answer,
        )
        if (
            full
            and item.span.answer == full[1]
            and re.search(r"(?:이름|성명)[은이가을를]?", question)
            and not re.search(r"직함|직책|직업|소속|함께|각각|포함|이름과|성명과", question)
            and re.match(r"[이가은는의](?:\s|[,.])", item.document["content"][selected["end"] :])
        ):
            return full.end(1)
    if item.support > 2 and re.search(r"(?:사용|이용|활용).*?(?:수단|방식|기법|기술)", question):
        # Keep an acronym and its original expansion together. A generic
        # label outside the parentheses is not part of the technology name.
        method = re.fullmatch(
            r"([A-Z]{2,8})\(([A-Za-z -]{3,64})\)\s+(?:업데이트\s+)?(?:기법|방식|기술)", answer
        )
        if (
            method
            and "".join(w[0] for w in re.findall(r"[A-Za-z]+", method[2])).upper() == method[1]
        ):
            return method.end(2) + 1
    if (
        re.search(r"누가|누구", question)
        and not re.search(r"원어|표기|영어|영문|외국어|별명|본명", question)
        and item.support > 1
        and item.span.score > 8
        and item.span.start == selected["start"]
        and re.fullmatch(
            r"[가-힣 ]{2,30}(?:\([A-Za-z .-]{2,50}\))?[과와]\s+[가-힣 ]{2,30}", item.span.answer
        )
        and re.fullmatch(re.escape(item.span.answer) + r"\([A-Za-z .-]{2,50}\)", answer)
        and any(
            s.start == selected["start"] and s.end == selected["end"] and s.score > 8
            for s in item.alternatives
        )
    ):
        return len(item.span.answer)
    if re.search(
        r"동시에|각각|모두|기간|시각|시간|몇\s*시|일시|언제부터|언제까지|몇\s*분", question
    ):
        return None
    if item.support > 0 and re.search(
        r"국가\s*수(?:는|가|[?？])|나라의?\s*수(?:는|가|[?？])", question
    ):
        countries = re.fullmatch(r"(\d+(?:,\d{3})*\s*개)국", answer)
        if (
            countries
            and not re.search(r"몇\s*개국|이상|이하|대략|약\s", question)
            and item.span.answer == answer
            and any(
                s.start == selected["start"] and s.answer == countries[1] and s.score > 4
                for s in item.alternatives
            )
        ):
            return countries.end(1)
    date = _DATE_TIME.fullmatch(answer)
    if (
        date
        and re.search(r"날짜|일자|몇\s*월\s*며칠", question)
        and item.span.answer == date[1]
        and item.span.start == selected["start"]
    ):
        return date.end(1)
    # When the question already supplies the counted noun, retain the
    # classifier only if that exact boundary was independently proposed.
    groups = re.fullmatch(r"(\d+(?:,\d{3})*\s*개)\s*(팀|기관|업체|학교|단체|회사|조)", answer)
    if (
        groups
        and re.search(r"몇\s*" + groups[2] + r"(?:인|이|입|[ ?？])", question)
        and item.support > 0
        and item.span.answer == answer
        and any(
            s.start == selected["start"] and s.answer == groups[1] and s.score > 4
            for s in item.alternatives
        )
    ):
        return groups.end(1)
    counted = _COUNT_NOUN.fullmatch(answer)
    if (
        counted
        and item.span.answer == counted[1]
        and item.span.start == selected["start"]
        and re.search(re.escape(counted[2]) + r"(?:의)?\s*수(?:는|가|를|[?？])", question)
    ):
        return counted.end(1)
    if item.support <= 0 or re.search(r"비교|이상|이하|증가|감소|얼마|어느\s*쪽|왜", question):
        return None
    # A request for the occasion does not include the object given for it.
    event = re.fullmatch(r"([가-힣]{2,16})\s+([가-힣]{2,12})", answer)
    if (
        event
        and event[2] in question
        and (
            re.search(r"언제를\s*위한|어떤\s*날", question)
            or (
                event[2] in {"대륙", "반도", "해협", "사막", "호수"}
                and re.search(
                    r"(?:어떤|어느|무슨)\s*" + event[2] + r"(?:을|를|이|가|에|의|인|[ ?？])",
                    question,
                )
                and item.span.answer == answer
            )
        )
    ):
        if any(
            s.start == selected["start"] and s.answer == event[1] and s.score > 4
            for s in (item.span, *item.alternatives)
        ):
            return event.end(1)
    return None


def agreed_source(question: str, readings: list[Reading]) -> Reading | None:
    """Resolve one shared answer in different passages without joining their quotes."""
    top = readings[0]
    if top.support < 2 or top.span.score < 12:
        return None
    # Require agreement on title, complete answer, and independent strong
    # support. Only an explicit link to the requested fact can break the tie.
    matches = [
        item
        for item in readings
        if item.document["title"] == top.document["title"]
        and item.span.answer == top.span.answer
        and not category_only(question, item.span.quote)
        and item.support >= 2
        and (item.span.score >= 12 or _explicit_end(question, item))
    ]
    if (
        len({item.document["id"] for item in matches}) < 2
        or len({item.span.quote for item in matches}) < 2
    ):
        return None
    if any(_NEGATED.search(item.span.quote) for item in matches):
        return None
    preferred = [item for item in matches if repeat_priority(question, item)]
    if len(preferred) != 1:
        return None
    if any(
        s not in preferred[0].span.quote
        for s in re.findall(r"\d+\s*(?:년|월|일|차|번째|대|회)", question)
    ):
        return None
    return preferred[0]
