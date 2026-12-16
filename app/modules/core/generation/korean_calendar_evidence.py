"""Verify Korean year references from a single contiguous passage."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row

_YEARS = re.compile(r"(?<!\d)(\d{4})\s*년(?!대)")
_PERIOD = re.compile(r"(?<!\d)(\d{4})년부터\s*([2-9]|10)년\s*(?:동안|간)")
_METRIC = re.compile(r"([가-힣]{1,16}[률율])(?:은|는|이|가|의|\s)")
_RATE = re.compile(
    r"(?<!\d)(\d{4}년)\s*(?:[가-힣 ]{1,35}?[은는이가]\s*)?"
    r"([+-]?\d{1,3}(?:\.\d+)?)\s*%(?!p|포인트|대|\s*(?:이상|이하|미만|초과))"
)
_ELAPSED = re.compile(
    r"(?<!\d)(\d{4})년(?:에|에는)?\s+[^.!?\n]{1,120}[.]\s*그로부터\s*"
    r"([1-9]\d?)년(?:이\s*(?:흐른|지난)|\s*후)\s+"
)


_OFFICE_QUESTION = re.compile(
    r"^\s*(\d{4})년(?:에|의)?\s+([가-힣]{2,12}?)(?:의)?\s+"
    r"(대통령|총리|수상|국왕|여왕|황제|천황|총독|시장|감독|회장)(?:은|는|이|가)?\s*누구"
)
_TENURE = r"\s*\((\d{4})년\s*[~∼–-]\s*(\d{4})년\)"
_TERM_DATE = r"(\d{4})년(?:\s*(?:0?[1-9]|1[0-2])월(?:\s*(?:0?[1-9]|[12]\d|3[01])일)?)?"
_SERVED = _TERM_DATE + r"부터\s*" + _TERM_DATE + r"까지\s*(?:재위|재임)(?:한|했던)\s+"


def office_holder(question: str, quote: str, answer: str) -> bool:
    """Resolve only an interior year of an explicit term of office, never a lifespan."""
    match = _OFFICE_QUESTION.match(question)
    if not match or not re.fullmatch(r"[가-힣]{2,12}(?:\s+[가-힣]{1,10}){0,4}", answer):
        return False
    subject = (
        r"^\s*"
        + re.escape(answer)
        + r"(?:\s+"
        + match[3]
        + r")?(?:\([^()\n]{0,130}\))?[은는이가]\s+"
    )
    office = match[2] + r"(?:의)?\s+(?:제?\s*\d+대\s*)?"
    for clause in (
        office + _TENURE + r"\s*" + match[3],
        office + match[3] + _TENURE,
        _SERVED + r"(?:제?\s*\d+대\s*)?" + office + match[3] + r"(?:이다|이었다|였다)",
    ):
        term = re.match(subject + clause, quote)
        if term and int(term[1]) < int(match[1]) < int(term[2]):
            return not re.search(r"아니|않|거짓|가상|후보|가정|가설|자칭|임시|대행|추정", quote)
    return False


def holder_name(question: str, item: Reading) -> Row:
    """Keep a title in the citation, using a proposed name at the very same position."""
    span = item.span
    request = _OFFICE_QUESTION.match(question)
    if request and span.answer.endswith(" " + request[3]) and item.document["title"] == span.answer:
        name = span.answer.removesuffix(" " + request[3])
        if any(
            s.answer == name and s.start == span.start and s.score > 8 for s in item.alternatives
        ):
            return {**vars(span), "end": span.start + len(name), "answer": name}
    return vars(span)


_ACCESSION = re.compile(
    r"^\s*([가-힣]{2,15})[은는이가]\s+(?:몇\s*년(?:도)?에?|언제|어느\s*해에?)\s+"
    r"(대통령|총리|시장|감독|회장|대표|의장|총장)[이가]\s*(?:되었|됐)(?:는가|나요|습니까|어|을까)[?？]?\s*$"
)


def term_start(question: str, item: Reading) -> Row | None:
    """Find a proposed start year in a titled biography, even when birth scored highest."""
    request = _ACCESSION.fullmatch(question)
    if not request or item.support <= 2:
        return None
    name, role = request.groups()
    title = item.document["title"].strip()
    if title == name:
        owner = re.escape(name)
    elif title.endswith(" " + name) and len(title) <= 60:
        owner = re.escape(title[: -len(name)]) + r"(?:[가-힣]{1,15} ){0,3}" + re.escape(name)
    else:
        return None
    body = item.document["content"]
    # Bind an implicit subject only across the adjacent, named biographical lead.
    lead = re.match(
        r"\s*(?:"
        + owner
        + r"(?:\([^()\n]{0,100}\))?[은는이가]\s+[^.!?\n]{0,60}?"
        + role
        + r"이다\.\s+|"
        + owner
        + r"[은는이가]\s+)"
        + r"(\d{4})년부터\s+(\d{4})년까지\s+(?:제\s*\d+대\s+)?"
        + role
        + r"\s*직을\s+맡(?:았다|았으며|았고)(?:[.,\s]|$)",
        body,
    )
    if not lead or int(lead[1]) >= int(lead[2]):
        return None
    for span in (item.span, *item.alternatives):
        if (
            span.score > 4
            and span.start == lead.start(1)
            and span.answer == lead[1] + "년"
            and lead.end() - 1 <= span.quote_end <= 480
            and not re.search(
                r"대행|임시|후보|예정|허위|오보|거짓|정정|가정|가상|아니|부인|반박|추정|취소|않|못|사칭|소문|가짜",
                body[: span.quote_end],
            )
        ):
            return {**vars(span), "quote_start": 0, "quote": body[: span.quote_end]}
    return None


def lifespan_year(question: str, answer: str, before: str, after: str) -> bool:
    """A birth year inside parentheses is not a term of office."""
    return bool(
        (request := _ACCESSION.fullmatch(question))
        and re.fullmatch(r"\d{4}년?(?:\s*\d{1,2}월\s*\d{1,2}일)?", answer)
        and re.search(re.escape(request[1]) + r"\s*\([^()\n]{0,90}$", before)
        and re.match(r"년?(?:\s*\d{1,2}월\s*\d{1,2}일)?\s*[~∼–-]", after)
        and not re.search(r"임기|재임|재직|당선|취임|" + request[2], before)
    )


def more_precise_date(question: str, item: Reading, others: list[Reading]) -> bool:
    """Prefer an attested day over a bare year for the same named subject and year."""
    if not re.search(r"언제|일자|날짜", question) or re.search(
        r"몇\s*년|어느\s*해|연도|해는|년도|언제부터|언제까지", question
    ):
        return False
    span = item.span
    date = re.fullmatch(r"(\d{3,4}년)\s*\d{1,2}월\s*\d{1,2}일", span.answer)
    title = item.document["title"]
    if not date or len(title) < 2 or title not in question or title not in span.quote:
        return False
    peers = [
        x for x in others if x.document["title"] == title and x.support > 1 and x.span.score > 8
    ]
    return (
        item.support > 1
        and span.score > 8
        and any(x.span.answer == date[1] for x in peers)
        and not any(
            x.span.answer.startswith(date[1]) and x.span.answer not in (date[1], span.answer)
            for x in peers
        )
    )


def _comparison(question: str, body: str) -> tuple[int, int, int, int] | None:
    """Only compare one named percentage with every requested year and a unique extremum."""
    period = _PERIOD.search(question)
    if not period or not re.search(r"해는|연도는|몇\s*년", question):
        return None
    lower = bool(re.search(r"가장\s*(?:낮|작)|최저", question))
    higher = bool(re.search(r"가장\s*(?:높|크|큰)|최고", question))
    metrics = set(_METRIC.findall(question))
    if lower == higher or len(metrics) != 1:
        return None
    first, count = map(int, period.groups())
    years = set(range(first, first + count))
    rates = [m for m in _RATE.finditer(body) if int(m[1][:-1]) in years]
    if len(rates) != count or {int(m[1][:-1]) for m in rates} != years:
        return None
    # Inline pairs and a compact enumeration must each identify the same measure.
    metric = metrics.pop()
    if len(_YEARS.findall(question)) != 1 or len(_PERIOD.findall(question)) != 1:
        return None
    for m in rates:
        prefix = body[m.end(1) : m.start(2)].strip()
        if prefix and (metric not in prefix or prefix[:-1] not in question):
            return None
        if not prefix:
            suffix = re.split(r"[.!?](?!\d)|\n", body[m.end() : m.end() + 95], maxsplit=1)[0]
            if metric not in suffix or set(_METRIC.findall(suffix)) - {metric}:
                return None
    left = max(body.rfind(mark, 0, rates[0].start()) for mark in ".!?\n") + 1
    stop = re.search(r"[.!?](?!\d)|\n", body[rates[-1].end() :])
    right = rates[-1].end() + stop.end() if stop else len(body)
    if (
        right - left > 600
        or metric not in body[left:right]
        or re.search(r"예상|전망|추정|아니라|정정|부인|목표|잠정", body[left:right])
    ):
        return None
    values = [Decimal(m[2]) for m in rates]
    target = (min if lower else max)(values)
    if values.count(target) != 1:
        return None
    answer = rates[values.index(target)]
    return left, answer.start(1), answer.end(1), right


_DAY_PART = r"(?:\d{4}년\s*)?(?:\d{1,2}월\s*)?\d{1,2}일"
_INTERVAL = re.compile(rf"(?<!\d)({_DAY_PART})\s*부터\s*({_DAY_PART})\s*까지")


def date_endpoint(question: str, item: Reading, row: Row) -> Row:
    """Isolate the requested endpoint of one explicit interval without moving the citation."""
    # A weekday in parentheses annotates a date. A request for the day
    # of the month does not ask for the weekday or the number of days.
    if (
        item.support > 0
        and re.search(r"(?:날[은이]|일자[는가]|날짜[는가])\s*며칠", question)
        and not re.search(
            r"몇\s*월|요일|기간|며칠간|일수|각각|부터.*까지|몇\s*시|시각|시간", question
        )
    ):
        day = re.fullmatch(
            r"(?:\d{4}년\s*)?(?:(?:1[0-2]|0?[1-9])월\s*)?((?:3[01]|[12]\d|0?[1-9])일)"
            r"(?:\([월화수목금토일](?:요일)?\))?(?:\s+자정)?(부터|까지)?",
            row["answer"],
        )
        if day and (not day[2] or "며칠" + day[2] in question):
            a, b = row["start"] + day.start(1), row["start"] + day.end(1)
            proposed = any(
                s.start == a and s.end == b and s.score > 4 for s in (item.span, *item.alternatives)
            )
            intervals = list(_INTERVAL.finditer(row["quote"]))
            endpoint = (
                day[2]
                and len(intervals) == 1
                and intervals[0].span(1 if day[2] == "부터" else 2)
                == (row["start"] - row["quote_start"], b - row["quote_start"])
            )
            if proposed or endpoint:
                return {**row, "start": a, "end": b, "answer": day[1]}
    # A single date with an attached endpoint particle also answers
    # a request for a day. A duration or a two-ended question does not.
    if item.support > 0 and item.span.score > 4:
        at = re.fullmatch(rf"({_DAY_PART})(까지|부터)", row["answer"])
        if (
            at
            and re.search(r"(?:며칠|몇\s*월\s*며칠|언제)" + at[2], question)
            and not re.search(r"기간|며칠간|일수|얼마|이전|이후|각각", question)
            and len(re.findall(r"부터|까지", question)) == 1
            and item.span.start == row["start"]
            and item.span.answer == at[1]
            and any(
                s.start == row["start"] and s.end == row["end"] and s.score > 0
                for s in item.alternatives
            )
        ):
            return {**row, "answer": at[1], "end": item.span.end}
    if item.support <= 0 or re.search(r"기간|얼마|며칠|일수|각각|얼마나|몇\s*일간|범위", question):
        return row
    begin = bool(re.search(r"시작|개시|개막|첫날|언제부터", question))
    finish = bool(re.search(r"끝나|끝났|끝난|종료|마감|폐막|마지막|언제까지", question))
    if begin == finish:
        return row
    matches = list(_INTERVAL.finditer(row["quote"]))
    if len(matches) != 1:
        return row
    match = matches[0]
    a, b = match.span(1 if begin else 2)
    base = row["quote_start"]
    # A single, opposite date is a disagreement. Only narrow an existing
    # answer which actually includes the requested endpoint and its unit.
    if not (row["start"] <= base + a < base + b <= row["end"]):
        return row
    if row["start"] < base + match.start() or row["end"] > base + match.end():
        return row
    if not any(
        s.start == base + a and s.end == base + b and s.score > 0
        for s in (item.span, *item.alternatives)
    ):
        return row
    return {**row, "answer": row["quote"][a:b], "start": base + a, "end": base + b}


_BOUNDARY_MONTH = re.compile(
    r"(?<![\d가-힣])(?:(작년|지난해|내년|올해|올|\d{4}년)\s*)?(1[0-2]|[1-9])월\s*(초|중순|말)"
)
_PERCENT = re.compile(r"(?<![\d.,+\-−])\d+(?:\.\d+)?%(?!포인트|p)")
_RATE_PREMISE = re.compile(
    r"([가-힣]{2,12})(?:가|이|은|는)\s*(?:연|월)?\s*(\d+(?:\.\d+)?%)"
    r"(?:일\s*(?:당시|때)|였을\s*때|이었을\s*때)"
)


def _same_observation(text: str) -> tuple[str, str, str] | None:
    matches = list(_BOUNDARY_MONTH.finditer(text))
    if not matches:
        return None
    match = matches[-1]
    if len(text) - match.end() > 50 or re.search(r"[.!?](?!\d)|\n|%", text[match.end() :]):
        return None
    year = match[1] or "올해"
    return ("올해" if year == "올" else year, match[2], match[3])


def dated_premise(question: str, item: Reading, row: Row) -> Row:
    """Keep both percentages in one quote only when their observation dates agree."""
    condition = _RATE_PREMISE.search(question)
    if (
        not condition
        or re.search(r"작년|지난해|내년|지난달|다음달|이전|이후", question)
        or item.support <= 2
        or not _PERCENT.fullmatch(row["answer"])
        or row["start"] != item.span.start
        or row["end"] != item.span.end
        or condition[2] in row["quote"]
        or len(_PERCENT.findall(question)) != 1
    ):
        return row
    # Separate measures are required. A repeated number or another
    # observation of the same series cannot establish the condition.
    target = re.search(
        r"([A-Z]{2,}\s*(?:비율|비중|지수)|[가-힣]{2,8}(?:율|률|비중))", question[condition.end() :]
    )
    if not target or target[1] == condition[1]:
        return row
    before = row["quote"][: row["start"] - row["quote_start"]]
    when = _same_observation(before)
    if not when or target[1] not in before[-40:] or _YEARS.search(question):
        return row
    body = item.document["content"]
    mentions = [m for m in _PERCENT.finditer(body) if m[0] == condition[2]]
    if len(mentions) != 1:
        return row
    at = mentions[0].start()
    start = max(0, at - 80)
    separators = list(re.finditer(r"[.!?](?!\d)|\n", body[start:at]))
    if separators:
        start += separators[-1].end()
    elif start:
        return row
    prefix = body[start:at]
    if condition[1] not in prefix[-40:] or _same_observation(prefix) != when:
        return row
    subject = re.escape(condition[1]) + r"(?:이|가|은|는)?\s+"
    if not re.search(subject + _BOUNDARY_MONTH.pattern + r"\s*(?:연|월)?\s*$", prefix):
        return row
    closing = re.search(r"[.!?](?!\d)|\n", body[at:])
    stop = at + closing.end() if closing else len(body)
    a, b = min(row["quote_start"], start), max(row["quote_end"], stop)
    quote = body[a:b]
    if len(quote) > 480 or re.search(r"아니라|부인|예상|전망|정정|추정|목표|오보|수정|취소", quote):
        return row
    return {**row, "quote": quote, "quote_start": a, "quote_end": b}


_PREVIOUS_COUNT = re.compile(
    r"(?:으)?로\s*(?:지난해|작년|전년)(?:의|에는|에)?\s*"
    r"(\d+(?:,\d{3})*(?:만\d*)?\s*명)(?:과|와)\s*(?:큰\s*)?(?:차이|비슷|같|유사)"
)


def _previous_count_requested(question: str) -> bool:
    return bool(
        re.search(r"(?<![가-힣])(?:작년|지난해|전년)(?:의|에|에는)?\s+", question)
        and re.search(r"몇\s*명", question)
        and not re.search(
            r"증가|감소|차이|늘었|줄었|대비|비교|올해|금년|이번|보다|각각|합계", question
        )
    )


def wrong_period_count(question: str, quote: str, answer: str, start: int) -> bool:
    return bool(
        _previous_count_requested(question)
        and re.fullmatch(r"\d+(?:,\d{3})*(?:만\d*)?\s*명", answer)
        and re.search(r"(?:올해|이번|금년)[^.!?。\n]{1,60}[은는이가]\s*$", quote[:start])
        and re.match(r"(?:으)?로\s*(?:지난해|작년|전년)", quote[start + len(answer) :])
    )


def _previous_count(question: str, item: Reading, chosen: Row) -> Row:
    """In 'this year's X people vs last year's Y people', recover only a proposed Y."""
    quote, left = chosen["quote"], chosen["quote_start"]
    start, end = chosen["start"] - left, chosen["end"] - left
    if not wrong_period_count(question, quote, chosen["answer"], start):
        return chosen
    match = _PREVIOUS_COUNT.match(quote, end)
    if (
        not match
        or re.search(r"아니|아닌|정정|잘못|오류|거짓|각각|추정치|약\s*\d", quote)
        or len(re.findall(r"\d(?:만)?\s*명", quote)) != 2
    ):
        return chosen
    a, b = left + match.start(1), left + match.end(1)
    if not any(
        s.start == a and s.end == b and s.score > 4 for s in (item.span, *item.alternatives)
    ):
        return chosen
    return {**chosen, "answer": match[1], "start": a, "end": b}


def dated_usage(question: str, readings: list[Reading]) -> Reading | None:
    """Prefer a dated statement about usage to a period mentioned in passing."""
    title = readings[0].document["title"]
    if not 2 <= len(title) <= 36 or not re.fullmatch(
        re.escape(title)
        + r"(?:이|가|은|는)\s*언제(?:부터)?\s*(?:시작(?:되었|됐|되|했)|쓰이기 시작했)(?:는가요?|나요|습니까)[?？]?",
        question,
    ):
        return None
    matches = []
    for item in readings:
        s = item.span
        if (
            item.document["title"] != title
            or item.support <= 2
            or s.score < 10
            or not re.fullmatch(
                r"\d{3,4}년(?:대)?|\d{1,2}세기(?:\s*(?:초|초반|중엽|후반|말))?", s.answer
            )
            or re.search(r"아니|않|추정|가설|불명|의혹|오류|사실무근|정정", s.quote)
        ):
            continue
        before = s.quote[: s.start - s.quote_start]
        after = s.quote[s.end - s.quote_start :]
        if re.search(
            r"(?<!\w)"
            + re.escape(title)
            + r"[이가은는]\s*(?:본격적으로\s*)?(?:쓰이게\s*될\s*때|사용되기\s*시작한\s*때|시작된\s*시기)(?:부터)?[는가]\s*$",
            before,
        ) and re.match(r"(?:부터|이었|이다)", after):
            matches.append(item)
    return matches[0] if len(matches) == 1 else None


def _entity_start(question: str, item: Reading, row: Row) -> Row:
    """Distinguish the start of the named entity's existence from a later merger."""
    title = item.document["title"]
    if (
        item.support <= 2
        or len(title) < 2
        or not re.fullmatch(
            re.escape(title)
            + r"(?:의)?\s+(?:설립|창설|성립)(?:일|연도)?[은는이가]?\s*언제(?:인가요?|입니까)?[?？]?",
            question,
        )
        or not re.fullmatch(r"\d{4}년", row["answer"])
        or not re.search(r"합병|통합|개칭|이전|재편|이관", row["quote"])
        or re.search(r"설립|창설|성립|수립", row["quote"])
    ):
        return row
    body = item.document["content"]
    lead = re.match(
        r"^\s*" + re.escape(title) + r"(?:\([^()\n]{0,100}\))?[은는이가]\s+"
        r"(\d{4}년)부터\s+(\d{4}년)까지\s+[^.!?。\n]{0,70}존재(?:한|했던|하던)",
        body,
    )
    if (
        not lead
        or not lead[1] < row["answer"] < lead[2]
        or re.search(r"가상|추정|가설|아니|부인|전신", lead[0])
    ):
        return row
    for alt in item.alternatives:
        if (
            alt.start == lead.start(1)
            and alt.end == lead.end(1)
            and alt.score > 8
            and alt.quote_end >= lead.end()
            and alt.quote.lstrip().startswith(title)
        ):
            return vars(alt)
    return row


def subgroup_percentage(question: str, item: Reading, row: Row) -> Row:
    """Link an overall percentage and one subgroup only through a common, named outcome."""
    conditions = _PERCENT.findall(question)
    if (
        item.support <= 2
        or item.span.score <= 8
        or len(conditions) != 1
        or not _PERCENT.fullmatch(row["answer"])
        or row["start"] != item.span.start
        or conditions[0] in row["quote"]
        or "전체" not in question
        or not re.search(r"몇\s*(?:퍼센트|%)", question)
        or re.search(r"차이|늘|줄|증감|비교|전년|다음|제외", question)
    ):
        return row
    groups = set(
        re.findall(r"(?:소|중|대)규모|중소기업|대기업|중견기업|남성|여성|청년층|고령층", question)
    )
    if len(groups) != 1 or not groups.issubset(set(re.findall(r"[가-힣]+", row["quote"]))):
        return row
    # Both rates must explicitly quantify the same quoted category.
    pattern = re.compile(
        r"(?<![\d.])(\d+(?:\.\d+)?%)인\s*[\d,]+(명|건|개)[이가]\s*[‘'“]([^’'”\n]{2,22})[’'”]"
    )
    body = item.document["content"]
    details = pattern.match(body, row["start"])
    if not details or details.end() > row["quote_end"]:
        return row
    matches = [
        m
        for m in pattern.finditer(body)
        if m[1] == conditions[0] and m.groups()[1:] == details.groups()[1:]
    ]
    if len(matches) != 1 or matches[0].end() >= row["quote_start"]:
        return row
    at = matches[0].start()
    left = max(body.rfind(c, 0, at) for c in ".!?。\n") + 1
    quote = body[left : row["quote_end"]]
    if (
        len(quote) > 480
        or "전체" not in body[left:at]
        or re.search(r"예상|추정|전망|목표|정정|아니라|다음해|전년|전년도|이듬해", quote)
        or len(_YEARS.findall(quote)) > 1
        or quote.count(row["answer"]) != 1
    ):
        return row
    return {**row, "quote_start": left, "quote": quote}


def calendar_context(question: str, item: Reading, chosen: Row) -> Row:
    """Preserve the premise alongside the selected literal in the public quote."""
    chosen = date_endpoint(question, item, chosen)
    chosen = _entity_start(question, item, chosen)
    chosen = subgroup_percentage(question, item, chosen)
    chosen = dated_premise(question, item, chosen)
    body = item.document["content"]
    if item.support <= 2 or item.span.score <= 4:
        return chosen
    chosen = _previous_count(question, item, chosen)
    if _PERIOD.search(question) and re.fullmatch(r"\d{4}년", chosen["answer"]):
        match = _comparison(question, body)
        if match:
            left, a, b, right = match
            if left <= chosen["start"] < chosen["end"] <= right and left <= item.span.start < right:
                return {
                    **chosen,
                    "answer": body[a:b],
                    "start": a,
                    "end": b,
                    "quote": body[left:right],
                    "quote_start": left,
                    "quote_end": right,
                }
    years = _YEARS.findall(question)
    if len(years) == 1 and years[0] not in _YEARS.findall(body):
        left = max(0, chosen["start"] - 220)
        part = body[left : chosen["start"]]
        for anchor in _ELAPSED.finditer(part):
            if _elapsed_year(anchor, part) == int(years[0]):
                at = left + anchor.start()
                first = max(body.rfind(mark, 0, at) for mark in ".!?\n") + 1
                if at - first > 60:
                    continue
                return {**chosen, "quote": body[first : chosen["quote_end"]], "quote_start": first}
    return chosen


def _elapsed_year(anchor: re.Match[str], before: str) -> int | None:
    tail = before[anchor.end() :]
    if len(tail) > 65 or re.search(r"[.!?\n]|\d+년|이듬해|다음\s*해|전년도|이후|이전", tail):
        return None
    if len(_YEARS.findall(anchor[0])) != 1 or re.search(
        r"예상|전망|추정|아니라|정정|부인|예정", anchor[0]
    ):
        return None
    return int(anchor[1]) + int(anchor[2])


def remaining_conditions(question: str, row: Row) -> str:
    """Remove only temporal constraints proven by this exact quote before numeric checks."""
    quote = row["quote"]
    a, b = row["start"] - row["quote_start"], row["end"] - row["quote_start"]
    if office_holder(question, quote, row["answer"]):
        return _YEARS.sub("", question, count=1)
    if period := _PERIOD.search(question):
        match = _comparison(question, quote)
        if match and match[1:3] == (a, b):
            return question[: period.start()] + question[period.end() :]
    years = list(_YEARS.finditer(question))
    if (
        len(years) == 1
        and question[years[0].end() :].startswith("도 ")
        and re.search(r"입시|입학|모집|신입생", question)
        and not re.search(r"전년|이듬해|다음|이전|이후|비교|시행일|발표일|공고일", question + quote)
    ):
        # A school intake is identified by its academic year. Keep other time
        # constraints, including calendar dates of admissions announcements.
        intake = re.findall(r"(?<!\d)(\d{4})\s*학년도", quote)
        if (
            intake == [years[0][1]]
            and not _YEARS.search(quote)
            and re.search(r"입시|입학|모집|신입생", quote)
            and not re.search(r"[.!?。！？\n]\s*", quote.strip().rstrip(".!?。！？"))
        ):
            return question[: years[0].start()] + question[years[0].end() + 1 :]
    if len(years) == 1 and (anchor := _ELAPSED.search(quote[:a])):
        if _elapsed_year(anchor, quote[:a]) == int(years[0][1]):
            return _YEARS.sub("", question, count=1)
    return question
