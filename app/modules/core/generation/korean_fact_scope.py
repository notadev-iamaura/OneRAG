"""Conservative checks on geographic, temporal and relational scope in a quotation."""

import re

_AREA = re.compile(r"(?<!\w)([가-힣]{2,14})\s+전역")
_SINGLE_PERIOD = re.compile(
    r"(?<![가-힣\d])(작년|지난해|올해|재작년|20\d\d년)\s*(?:[1-9]|1[0-2])월(?:에는|에|부터|의|\s)"
)
_RENAME = re.compile(
    r"(\w{2,24})에서\s+(\w{2,24}?)(?:으로|로)\s*(?:이름|명칭|상호)을\s*(?:변경|바)"
)
_NAME_PAIR = re.compile(
    r"(?<!\w)(\w{2,30}?)(?:이|가|은|는)\s*['‘“]?(\w{2,30}?)['’”]?(?:으로|로)\s*(?:이름|명칭|상호)을\s*(?:변경|바)"
)


def _reversed_rename(question: str, quote: str) -> bool:
    requested = _RENAME.search(question)
    if not requested or re.search(r"이전|다시|복원|되돌|원래|아닌", question):
        return False
    old, new = requested.groups()
    # Keep the same optional noun on both sides of the transition.
    seen = set()
    for left, right in _NAME_PAIR.findall(quote):
        for a, b in [(old, new), (new, old)]:
            if left.startswith(a) and right.startswith(b) and left[len(a) :] == right[len(b) :]:
                seen.add((a, b))
    return seen == {(new, old)} and new != old


def unsupported_scope(question: str, answer: str, quote: str, start: int, title: str) -> bool:
    """Check whether the selected mention covers the requested population and relation."""
    area = _AREA.search(question)
    if (
        area
        and not re.search(r"일부|제외|아닌|비교|각각", question)
        and _AREA.search(quote)
        and area[1] not in _AREA.findall(quote)
    ):
        return True
    organization = re.match(
        r"^\s*(\w{2,15}(학교|병원|연구소|법원|시청|도서관))(?:은|는|가|이)\s*(?:어느\s*지역|어디)",
        question,
    )
    if (
        organization
        and organization[1] not in title
        and organization[1] not in quote
        and re.match(r"[가-힣]{1,12}" + organization[2], quote[start + len(answer) :])
    ):
        return True
    if _reversed_rename(question, quote):
        return True
    if (
        re.search(r"위험이\s*있|우려가\s*있", question)
        and not re.search(r"없|아닌|해소|막기", question)
        and not re.search(
            r"위험|우려|염려|경고|가능성|문제(?:가|도)\s*(?:되|있|발생|생)|촉발|수\s*있|걱정|부작용|부추",
            quote,
        )
    ):
        return True

    if re.search(r"몇\s*명|인원|인구|사람\s*수", question) and not re.search(
        r"월|분기|반기|동안|부터|까지|기준|작년보다|지난해보다|하루|일간|당시", question
    ):
        # A single named month does not establish the annual total.
        month = _SINGLE_PERIOD.search(quote[:start])
        if (
            month
            and re.search(r"(?<![가-힣\d])" + month[1], question)
            and re.search(r"\d[\d,.만천억여 ]*명", answer)
            and not re.search(r"연간|한 해|누적|연말|12월까지|1월부터|한해|전체|전년", quote)
            and not re.search(r"[.!?。\n]", quote[month.end() : start])
        ):
            return True

    if re.search(r"날짜(?:는|가|를|[?？])", question) and not re.search(
        r"대략|무렵|시기|전후|대충|쯤|예상", question
    ):
        if re.fullmatch(
            r"(?:(?:올해|지난해|\d{4}년)\s*)?(?:이달|지난달|다음\s*달|\d{1,2}월)\s*(?:초|중순|말)",
            answer,
        ):
            return True

    # A count alone cannot quantify a named physical property.
    if re.search(
        r"(밀도|농도|온도|부피|무게|압력|속력)(?:는|은|가|이)?\s*(?:무엇|얼마|몇|[?？])", question
    ) and re.fullmatch(r"\d[\d.,]*\s*(?:개|명|종|가지|대|곳)", answer):
        return True

    if (
        re.search(r"어느\s*나라|기원지|발상지", question)
        and not re.search(r"제외|아닌|빼고|않", question)
        and re.match(
            r"인?(?:,\s*[가-힣]{2,10}인){0,3}(?:을|를)\s*(?:제외|뺀)", quote[start + len(answer) :]
        )
    ):
        return True
    return False
