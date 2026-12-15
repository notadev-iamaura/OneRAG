"""Tie an answer to the subject, event and scope of the statement that contains it."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row

_EVENT = re.compile(
    r"^([가-힣]{2,12}?(?: [가-힣]{1,12}?){0,6}?)(?:은|는|이|가|의)?\s+"
    r"(?:(?:언제|몇\s*년(?:도)?에?)\s*)?(태어|출생|사망|서거|별세)"
)
_DATE = r"\d{3,4}년(?:\s*\d{1,2}월(?:\s*\d{1,2}일)?)?"
_LIFESPAN = re.compile(
    rf"^\s*([가-힣 ]{{2,56}})\s*\([^()\d\n]{{0,80}}?({_DATE})\s*[~∼–-]\s*({_DATE})\)"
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


def attributed_repeat(question: str, item: Reading, row: Row) -> Row | None:
    """Keep both statements when an immediate repetition names the owner of a claim."""
    answer = row["answer"]
    proposal = item.span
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


def complete_definition(question: str, item: Reading, row: Row) -> Row | None:
    """Preserve a directly attached defining clause on an independently located term."""
    span = item.span
    name = item.document["title"]
    if (
        item.support <= 0
        or span.score <= 4
        or not name
        or len(name) < 2
        or not re.fullmatch(
            re.escape(name) + r"(?:이란|란|이란\s*것은)\s*(?:무엇(?:인가요?|입니까)?)?[?？]?",
            question.strip(),
        )
        or span.start != row["start"]
        or span.end > row["quote_end"]
        or not row["quote"].lstrip().startswith(name)
        or not span.answer.startswith(row["answer"])
        or not re.match(
            r"(?:으)?로서,\s*(?:특히|주로|구체적으로)\s+", span.answer[len(row["answer"]) :]
        )
        or not re.match(r"이다[.。]", item.document["content"][span.end :])
        or _NEGATED.search(span.answer)
        or re.search(r"[.\n!?。]|아니라|그러나|반면|다만", span.answer)
        or not any(
            alt.start == row["start"] and alt.end == row["end"] and alt.score > 3
            for alt in item.alternatives
        )
    ):
        return None
    return {**row, "end": span.end, "answer": span.answer}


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
    origin = next((x for x in readings if x.document["id"] == chosen["source_id"]), None)
    if (
        not origin
        or origin.support < 2
        or origin.span.score < 8
        or chosen["answer"] != origin.span.answer
    ):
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


def statement_scope(question: str, item: Reading, selected: Row) -> Row:
    """Keep modal and time qualifiers unless the request has already fixed their meaning."""
    answer = selected["answer"]
    start = selected["start"]
    if item.support <= 0:
        return selected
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
    """Return the length of a complete date or count when followed by a redundant qualifier."""
    answer = selected["answer"]
    if re.search(
        r"동시에|각각|모두|기간|시각|시간|몇\s*시|일시|언제부터|언제까지|몇\s*분", question
    ):
        return None
    date = _DATE_TIME.fullmatch(answer)
    if (
        date
        and re.search(r"날짜|일자|몇\s*월\s*며칠", question)
        and item.span.answer == date[1]
        and item.span.start == selected["start"]
    ):
        return date.end(1)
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
    if event and event[2] in question and re.search(r"언제를\s*위한|어떤\s*날", question):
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
        and item.support >= 2
        and item.span.score >= 12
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
