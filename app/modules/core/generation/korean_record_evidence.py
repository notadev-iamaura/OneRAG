"""Find named roles and dates in a single article, retaining the original source coordinates."""

from __future__ import annotations

import re
from itertools import pairwise
from typing import TYPE_CHECKING

from .korean_evidence_safety import safe_mention
from .korean_span_reader import _cited_span

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row


def _executive(question: str, item: Reading, row: Row) -> Row | None:
    """An organization is not the person who represents it."""
    title = item.document["title"]
    company = re.match(r"([A-Z]{2,10})\s", question)
    if (
        not company
        or not title.startswith(company[0])
        or not row["answer"].startswith(company[1])
        or not re.search(
            r"(?:회사의?\s*)?(?:대표|대표이사|CEO)(?:의)?\s*(?:이름|성명|는\s*누구)", question
        )
        or re.search(r"전임|후임|당시|설립자|창업자|각각|역대|공동|\d", question)
        or item.span.score < 4
        or item.support <= 2
    ):
        return None
    body = item.document["content"]
    owner = re.escape(company[1])
    roles = list(
        re.finditer(r"(?<!\w)" + owner + r"\s+(?:대표이사|대표|CEO)(?=[은는이가의\s,.])", body)
    )
    if len(roles) != 1:
        return None
    prefix = body[: roles[0].start()]
    name = re.search(
        r"(?:^|[.!?。]\s+|\n)([가-힣]{1,10}(?: [가-힣]{1,10}){0,2})\([A-Za-z .-]{3,45}\)\s+$",
        prefix,
    )
    if not name or len(name[1]) < 2:
        return None
    cited = _cited_span(
        body,
        item.span.document_index,
        row["source_id"],
        name.start(1),
        name.end(1),
        item.span.score,
    )
    if roles[0].end() > cited.quote_end or re.search(
        r"아닌|아니|사칭|내정|후보|퇴임|전임|정정|부인", cited.quote
    ):
        return None
    return vars(cited)


def _speaker(question: str, item: Reading, row: Row) -> Row | None:
    """Link a later surname and position to a unique earlier full introduction."""
    named = re.fullmatch(
        r"([가-힣]{2,5})\s+(교수|기자|대표|위원|감독|애널리스트|연구원|변호사)", row["answer"]
    )
    if (
        not named
        or not re.search(r"이름|성명|누구", question)
        or not re.search(r"말한|발언|주장|언급|강조|밝힌|설명", question)
        or row["start"] != item.span.start
        or item.span.score < 4
        or item.support < 2
    ):
        return None
    body = item.document["content"]
    if not re.match(r'[은는이가]\s*[“"]', body[row["end"] :]):
        return None
    names = list(
        re.finditer(
            r"(?<!\w)("
            + named[1]
            + r"\s+[가-힣]{2,6})\s+(?:[A-Z]{2,10}\s+)?(?:선임\s+|수석\s+)?"
            + named[2]
            + r"[은는이가]",
            body,
        )
    )
    if len(names) != 1 or names[0].end() > row["start"]:
        return None
    target = names[0]
    a, b = target.span(1)
    if not any(s.start == a and s.end == b and s.score > 0 for s in item.alternatives):
        return None
    left = max(body.rfind(mark, 0, a) for mark in ".!?\n") + 1
    quote = body[left : row["quote_end"]]
    if len(quote) > 620 or re.search(r"동명이인|정정|아니라|오보|허위|반박", quote):
        return None
    return {**row, "start": a, "end": b, "answer": target[1], "quote_start": left, "quote": quote}


_DAYS = {"첫": 1, "첫째": 1, "둘째": 2, "셋째": 3, "넷째": 4, "다섯째": 5, "여섯째": 6, "일곱째": 7}


def _schedule(question: str, item: Reading, row: Row) -> Row | None:
    """Prefer the requested day in a consecutive schedule over its introductory list."""
    ordinal = re.search(r"(?<!\w)(" + "|".join(_DAYS) + r")\s*날", question)
    body, answer = item.document["content"], row["answer"]
    if (
        not ordinal
        or item.support < 2
        or not re.fullmatch(r"[가-힣A-Za-z]{2,15}", answer)
        or body.count(answer) < 2
        or re.search(r"부터|각각|전날|다음날|연기|취소", question)
    ):
        return None
    days = list(re.finditer(r"[▲▶▪]\s*(\d{1,2})일\s+", body))
    position = _DAYS[ordinal[1]] - 1
    if len(days) < max(position + 1, 2) or len(days) > 120:
        return None
    starts = (
        [0]
        + [i for i in range(1, len(days)) if int(days[i][1]) <= int(days[i - 1][1])]
        + [len(days)]
    )
    candidates = []
    for left, right in pairwise(starts):
        if right - left < max(position + 1, 2):
            continue
        numbers = [int(m[1]) for m in days[left:right]]
        if not 1 <= numbers[0] <= numbers[-1] <= 31 or numbers != list(
            range(numbers[0], numbers[0] + len(numbers))
        ):
            continue
        index = left + position
        start = days[index].start()
        limit = days[index + 1].start() if index + 1 < len(days) else len(body)
        text = body[start:limit].rstrip()
        if (
            len(text) > 200
            or text.count(answer) != 1
            or re.search(r"취소|변경|연기|미정", text)
            or not any(
                token in text and token in question
                for token in (
                    "쿠폰",
                    "할인",
                    "행사",
                    "공연",
                    "출연",
                    "세션",
                    "발표",
                    "강연",
                    "특강",
                )
            )
        ):
            continue
        candidates.append((start, text))
    if len(candidates) != 1:
        return None
    start, text = candidates[0]
    a = start + text.index(answer)
    return safe_mention(
        item.document,
        row,
        {
            **row,
            "start": a,
            "end": a + len(answer),
            "quote_start": start,
            "quote_end": start + len(text),
            "quote": text,
        },
    )


def term_origin(question: str, readings: list[Reading]) -> Reading | None:
    """Match a named originator to an independent first-use statement in the same article."""
    if len(readings) < 2 or not re.search(r"기업|회사|단체|기관|매체|웹사이트", question):
        return None
    title = readings[0].document["title"]
    if not 2 <= len(title) <= 35 or not re.match(
        re.escape(title)
        + r"(?:이?라는|이?란)?\s+(?:용어|표현|명칭)[을를]\s*(?:처음|최초로)\s*(?:사용|쓴|제시)",
        question,
    ):
        return None
    matches = []
    for x in readings:
        span = x.span
        if (
            x.document["title"] != title
            or x.support < 3
            or span.score < 12
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{1,35}|[가-힣]{2,16}", span.answer)
            or not re.search(r"시작되|유래했|처음\s*사용", span.quote)
            or re.search(r"아니|않|가설|추정|의혹|정정|다른", span.quote)
        ):
            continue
        date = re.search(
            r"이\s*(?:용어|표현|명칭)[은는]\s+(\d{4}년)\s*\d{1,2}월\s*\d{1,2}일\s+"
            + re.escape(span.answer)
            + r"\s+(?:웹사이트|회사|매체|기관|단체)[이가]",
            span.quote,
        )
        if date and any(
            y.document["id"] != x.document["id"]
            and y.document["title"] == title
            and y.support > 2
            and title in y.span.quote
            and date[1] in y.span.quote
            and re.search(r"(?:처음으로|최초로).{1,36}사용", y.span.quote)
            and not re.search(r"다른|아니|않|정정|가설|추정|의혹", y.span.quote)
            for y in readings
        ):
            matches.append(x)
    return matches[0] if len(matches) == 1 else None


def _episode(question: str, item: Reading, row: Row) -> Row | None:
    """Use an explicit episode number over the order of a cast list."""
    ordinal = re.search(r"(?<!\w)(첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번째", question)
    span = item.span
    if (
        not ordinal
        or "출연" not in question
        or not re.search(r"출연|등장", row["quote"])
        or not re.search(r"[,、]", row["quote"])
        or span.answer != row["answer"]
        or span.start == row["start"]
        or item.support <= 1
        or span.score < 8
        or re.search(r"시즌|각각|회차별|순서대로|회\s*(?:안|중|내)", question)
    ):
        return None
    n = "첫 두 세 네 다섯 여섯 일곱 여덟 아홉 열".split().index(ordinal[1]) + 1
    statement = re.escape(span.answer) + rf"[은는이가]\s*제?\s*{n}(?:회|화)에\s*출연(?:했|한|하|할)"
    if (
        not re.match(statement, span.quote[span.start - span.quote_start :])
        or re.search(r"무산|취소|아니|불발|오보|정정|거절|철회", span.quote)
        or re.search(r"출연했|출연한", question)
        and "예정" in span.quote
    ):
        return None
    return safe_mention(item.document, row, vars(span))


def _appointment(question: str, item: Reading, row: Row) -> Row | None:
    """Keep the authorization and its concrete exercise in the same citation."""
    answer = row["answer"]
    if (
        item.support <= 1
        or item.span.score < 8
        or not re.search(r"선임|임명|임용", question)
        or not re.search(r"권한|인사권|결정", question)
        or not re.fullmatch(r"[가-힣]{2,12}", answer)
        or not re.search(r"인사권[은이]\s*" + answer + r"에게\s*있다[.]$", row["quote"])
    ):
        return None
    body = item.document["content"]
    end = row["quote_end"]
    action = re.match(
        r"\s+(" + answer + r")[이가은는]\s+[^.?!。\n]{1,128}최종\s*(선임|임명|임용)한다[.]",
        body[end:],
    )
    if not action or action[2] not in question or re.search(r"다른|아니|제외|대신", action[0]):
        return None
    target = end + action.start(1)
    right = end + action.end()
    if not any(s.start == target and s.score > 4 for s in item.alternatives):
        return None
    return safe_mention(
        item.document,
        row,
        {
            **row,
            "start": target,
            "end": target + len(answer),
            "quote_end": right,
            "quote": body[row["quote_start"] : right],
        },
    )


def _adjacent_date(question: str, item: Reading, row: Row) -> Row | None:
    """Resolve a local time reference using an event and its adjacent sentence."""
    if item.support <= 0 or not re.search(r"언제|날짜|시기|때는|일자", question):
        return None
    body = item.document["content"]
    span = item.span
    left, right = row["quote_start"], row["quote_end"]
    if row["answer"] == "이날" and span.score > 4 and span.end <= left:
        if not re.fullmatch(r"(?:지난\s*)?\d{1,2}일", span.answer) or left - span.start > 200:
            return None
        if not row["quote"].startswith("이날 ") or body[span.quote_end : left].strip():
            return None
        event = re.search(r"(협약|개막|출범|준공|시상|개통|발대)식", row["quote"])
        if not event or event[0] not in question or event[1] not in span.quote:
            return None
        # A separate date of reporting belongs to the reporting verb only.
        following = body[span.end : left]
        dates = re.findall(r"(?<!\d)\d{1,2}일", following)
        if dates and (
            len(dates) > 1
            or not re.search(
                r"(?:다고|라며)\s*" + dates[0] + r"\s*(?:밝혔다|전했다|보도했다)[.]\s*$", following
            )
        ):
            return None
        start, stop, left = span.start, span.end, span.quote_start
    elif (
        re.fullmatch(r"\d+년\s*(?:내|이내)", row["answer"])
        and re.search(r"가능|수\s*있게|시행|효력", question)
        and not re.search(r"기간|이내|기한|몇\s*년|얼마", question)
    ):
        # A deadline is distinct from the date a measure takes effect.
        rule = re.search(
            r"(개혁안|개정안|법안|시행령|조례)[을를]\s*[^.]{0,24}발표했다[.]$", row["quote"]
        )
        if not rule:
            return None
        match = re.match(
            r"\s+이\s*"
            + rule[1]
            + r"[은는]\s+((?:내달|다음\s*달|올해\s*\d{1,2}월|\d{1,2}월)\s*\d{1,2}일)부터\s*시행된다[.]",
            body[right:],
        )
        if not match:
            return None
        start, stop = right + match.start(1), right + match.end(1)
        if not any(
            s.start == start and s.end == stop and s.score >= span.score - 2
            for s in item.alternatives
        ):
            return None
        right += match.end()
    else:
        return None
    quote = body[left:right]
    if len(quote) > 500 or re.search(r"아니|취소|오보|정정|철회|연기되|미정|추정", quote):
        return None
    return {
        **row,
        "answer": body[start:stop],
        "start": start,
        "end": stop,
        "quote": quote,
        "quote_start": left,
        "quote_end": right,
    }


def _issuer(question: str, item: Reading, row: Row) -> Row | None:
    """Distinguish an issuing authority from an organization reporting statistics."""
    body = item.document["content"]
    if (
        item.support < 2
        or item.span.score < 8
        or not re.search(r"(?:자격|인증|허가)[을를]?\s*(?:부여|발급|승인|내준)", question)
        or not re.search(r"단체|기관|어디", question)
        or not re.match(r"에\s*따르면", body[row["end"] :])
    ):
        return None
    choices = []
    for alt in item.alternatives:
        if (
            alt.score < 6
            or not re.fullmatch(r"[가-힣 ]{2,32}(?:\([A-Z]{2,10}\))?", alt.answer)
            or not re.match(
                r"(?:으)?로부터\s+[^.?!\n]{0,40}(?:인증|허가|자격)[을를]\s*(?:받|획득|취득)",
                body[alt.end :],
            )
        ):
            continue
        text = body[alt.quote_start : alt.quote_end]
        # A definition in the very next sentence can specify the powers
        # granted by this certificate. Keep both sentences in the citation.
        following = re.match(
            r"\s+([가-힣]{0,10}(?:인증|허가|자격))(?:이란|란)\s+[^.?!。\n]{1,160}[.。]",
            body[alt.quote_end :],
        )
        if following and following[1] in body[alt.end : alt.quote_end]:
            text += following[0]
        if re.search(r"받지|아니|철회|취소|허위|미정|예정|신청|불허|거부|못했|의혹|위조", text):
            continue
        requested = re.findall(r"생산|제조|판매|사용|운영|수출|수입|영업", question)
        if not requested or not all(
            re.search(r"양산|생산|제조" if t in {"생산", "제조"} else t, text) for t in requested
        ):
            continue
        choices.append({**vars(alt), "quote": text, "quote_end": alt.quote_start + len(text)})
    if not choices or len({c["end"] for c in choices}) != 1:
        return None
    return min(choices, key=lambda s: s["start"])


def linked_count(question: str, item: Reading) -> Row | None:
    """Use the preceding survey and its stated reason to disambiguate a count."""
    span, body = item.span, item.document["content"]
    percent = re.findall(r"(?<![\d.,])\d+(?:\.\d+)?%", question)
    if (
        item.support < 4
        or span.score < 12
        or len(percent) != 1
        or not re.fullmatch(r"\d+명", span.answer)
        or not re.search(r"추천|선택", question)
        or not re.match(r"^(?:연\s*)?\d+(?:\.\d+)?%\s*(?:정도|안팎|가량)", question)
        or not re.search(r"몇\s*명|사람\s*수|인원", question)
        or not re.search(r"정도|안팎|가량", question)
        or re.search(r"아닌|제외|각각|합계|이상|이하|초과|미만|차이|몇\s*배", question)
        or not re.search(r"선택을\s*받았다[.]$", span.quote)
    ):
        return None
    prev = body[: span.quote_start].rstrip()
    left = max(prev.rfind(x, 0, -1) for x in ".!?\n") + 1
    if not re.search(r"(?:추천|선택)했다[.]$", prev[left:]):
        return None
    reason = re.match(r"\s+([^.!?\n]{1,128}이유에서다[.])", body[span.quote_end :])
    if not reason or not re.search(
        r"(?<![\d.,])" + re.escape(percent[0]) + r"\s*(?:정도|안팎|가량)", reason[1]
    ):
        return None
    end = span.quote_end + reason.end()
    quote = body[left:end]
    if (
        len(quote) > 420
        or len(re.findall(r"\d+\s*명", quote)) != 1
        or re.search(r"아니|않|못했|정정|실패|철회|허위|반박", quote)
        or not any(
            w in question and w in reason[1]
            for w in ("수익", "증가", "감소", "할인", "인상", "인하")
        )
    ):
        return None
    return {**vars(span), "quote": quote, "quote_start": left, "quote_end": end}


def record_evidence(question: str, item: Reading, row: Row) -> Row:
    return (
        _episode(question, item, row)
        or _appointment(question, item, row)
        or _adjacent_date(question, item, row)
        or _issuer(question, item, row)
        or _executive(question, item, row)
        or _speaker(question, item, row)
        or _schedule(question, item, row)
        or row
    )
