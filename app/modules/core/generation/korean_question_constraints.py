"""Conservative checks on the attributed statement, independent of model scores."""

import re

# Only treat an explicit contrast as a veto. Silence is not a contradiction.
_DIRECTIONS = (
    ("증가|상승|인상|확대|올랐|늘었", "감소|하락|인하|축소|내렸|줄었"),
    ("후임|후계", "전임|전임자"),
    ("인수한|인수했|사들인", "매각한|매각했|팔아넘긴"),
    ("승리|이겼|우승하", "패배|패했|졌으"),
    ("찬성|지지했", "반대|반발했"),
)
_PAIRS = [(re.compile(a), re.compile(b)) for a, b in _DIRECTIONS]
_YEAR = re.compile(r"(?<!\d)(\d{4})\s*년")
_HOURS = re.compile(r"(?<![가-힣0-9.,])([한두세네]|다섯|여섯|일곱|여덟|아홉|열|\d+)\s*시간")
_NUMBERS = dict(zip("한 두 세 네 다섯 여섯 일곱 여덟 아홉 열".split(), range(1, 11), strict=True))
_SUBJECT = re.compile(
    r"^\s*([가-힣A-Za-z]{3,})(?:에서|에서는|에서의|에게|으로부터|의|은|는|이|가)\s"
)
_GENERIC = {"우리나라", "그중에서", "사람들", "대부분", "이들", "전세계", "세계에서"}
_ALIAS = re.compile(r"[A-Z]{2,}|[가-힣]{2,}\s*[(（]")


_OFFICE = re.compile(
    r"(?<!\d)(?:제\s*)?(\d{1,4})대\s*(대통령|국왕|황제|총독|총리|수상|교황|여왕|감독|회장)"
)


def numbered_office(question: str, quote: str) -> bool | None:
    """Return an explicit match or conflict, leaving silent statements undecided."""
    request = _OFFICE.search(question)
    if request and not _OFFICE.search(question, request.end()):
        orders = {number for number, role in _OFFICE.findall(quote) if role == request[2]}
        if orders:
            return request[1] in orders
    return None


_TAG = re.compile(r"(?:\[\[)?(?:분류|category)\s*[:：]\s*.+", re.IGNORECASE)


def category_only(question: str, body: str) -> bool:
    """Index labels can identify a topic, but cannot by themselves explain an event."""
    if re.search(
        r"분류(?:명|표|항목|는|가|를|에|로|[?？]|$)|카테고리|색인|태그|category",
        question,
        re.IGNORECASE,
    ):
        return False
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    return bool(lines) and all(_TAG.fullmatch(line) for line in lines)


def mismatched_name(question: str, answer: str, quote: str, start: int) -> bool:
    """Limit a naming conflict to the selected mention, not another name in the sentence."""
    if re.search(r"차이|비교|둘 다|각각|동일|같은|모두", question):
        return False
    for wanted, related in (
        ("학명", r"속명|통칭|별명|일반명"),
        ("본명", r"예명|필명|별명|가명"),
        ("법인명", r"브랜드명|상품명|서비스명"),
    ):
        if wanted not in question or re.search(related, question):
            continue
        if wanted == "학명" and re.search(r"속(?:의)?\s*학명|속명", question):
            continue
        suffix = quote[start + len(answer) :]
        prefix = quote[:start]
        if re.search(rf"""{wanted}(?:은|는|이|가|[:：])\s*['"‘“《]?$""", prefix):
            continue
        if re.match(rf"""['"’”》]?(?:이?라는|이?란|이?라고 하는)\s*(?:{related})""", suffix):
            return True
        if re.search(rf"""(?<![가-힣])(?:{related})(?:은|는|이|가|[:：])\s*['"‘“《]?$""", prefix):
            return True
    return False


_NAMED_ROLE = re.compile(
    r"^\s*([가-힣]{3,4})\s+(?:교수|박사|판사|변호사|기자|의원|원장|회장|대표|감독|장관|위원장|연구위원)(?:은|는|이|가|의)\s"
)
_LOCATION_REQUEST = re.compile(
    r"(?:발생지|기원지|고향|출생지|발상지|소재지|위치|개최지|본거지)(?:은|는|가|이)?\s*(?:어디|어느|[?？])"
)


def attribution_conflict(question: str, title: str, body: str, after: str) -> bool:
    """A time expression cannot establish a place, or another person's article a named role."""
    short = re.match(
        r"^\s*([가-힣])\s*(사장|회장|이사|대표|교수|박사|의원|장관)(?:은|는|이|가|의)\s", question
    )
    if (
        short
        and short[1] not in {"전", "현", "부", "새", "그", "이", "각", "총"}
        and not re.search(short[1] + r"[가-힣]{0,2}\s*" + short[2], title + " " + body)
    ):
        return True
    who = _NAMED_ROLE.match(question)
    if (
        who
        and not who[1].endswith(("의", "담당", "학교", "위원회", "나라"))
        and who[1] not in title
        and who[1] not in body
    ):
        return True
    if _LOCATION_REQUEST.search(question) and re.match(
        r"\s*(?:당시|시대|재위|집권|사후|생전)", after
    ):
        return True
    return False


def partial_relief(question: str, quote: str) -> bool:
    """A partial reduction explicitly assigned to one group is not a full exemption."""
    if not re.search(r"면제|전액\s*(?:감면|지원)", question) or re.search(
        r"여부|일부|부분|이외|제외|아닌|비교|차이|받지", question
    ):
        return False
    if not re.search(r"감면|면제|지원", quote):
        return False
    assigned = re.findall(r"(?<![가-힣])([가-힣]{3,12})(?:은|는)\s*(\d{1,3})%", quote)
    for label, rate in assigned:
        if 0 < int(rate) < 100 and re.match(re.escape(label) + r"(?:의|에서|은|는)?\s", question):
            if re.search(re.escape(label) + r"\s+(?:이외|외|제외)[^.!?\n]{0,20}100%", quote):
                return True
    return False


def incompatible(question: str, quote: str, title: str, body: str) -> bool:
    if numbered_office(question, quote) is False or partial_relief(question, quote):
        return True
    # Two events of the same type may affect the same region. A count
    # for one of them is not evidence for the other.
    storm = re.match(
        r"^(태풍|허리케인|사이클론)\s+([가-힣A-Za-z]{2,20}?)(?:으로|로|에|의|이|가)\s", question
    )
    if (
        storm
        and re.match(re.escape(storm[1]) + r"\s+", title)
        and storm[2] not in title
        and storm[2] not in body
    ):
        return True
    # Preserve sub-year precision in a dated cost record.
    duration = re.search(r"(?<![\d.])([1-9]\d?)년간", question)
    if (
        duration
        and re.search(r"비용|개발비|소요액|예산", question)
        and re.match(r"\s*(?:연구|사업|개발|공사)?(?:개발)?(?:비|비용|예산)\s*[:：]", quote)
        and body.count(quote) == 1
    ):
        context = body[: body.index(quote)].split("\n\n")[-1][-180:]
        recorded = re.findall(
            r"(?:연구|사업|개발|공사)\s*기간\s*[:：]\s*(\d+)년(?:\s*(\d+)개월)?", context
        )
        if len(recorded) == 1 and (recorded[0][0] != duration[1] or int(recorded[0][1] or 0) > 0):
            return True
    # A nearby landmark in another city cannot supply a count for the named river.
    river = re.match(r"^([가-힣]{2,12})\s+강(?:에는|에|의|에서)\s+", question)
    if (
        river
        and re.search(r"몇|수는|개수", question)
        and river[1] + "강" not in "".join((title + " " + body).split())
        and re.search(r"(?<!\w)[가-힣]{2,12}\s+강[이가은는]", body)
    ):
        return True
    if re.search(r"공식\s*(?:종교|언어|명칭|입장|발표|기록)", question) and not re.search(
        r"공식|국교|공용어|법정|정식", quote
    ):
        return True
    definition = re.match(r"^\s*([가-힣]{2,12}?)(?:이란|란)\s*무엇", question)
    if (
        definition
        and title.startswith(definition[1] + " ")
        and title in quote
        and definition[1] not in body.replace(title, "")
    ):
        return True
    if ratio := re.search(r"(?<!\d)([1-9]\d{0,3})분의\s*([1-9]\d{0,3})(?!\d)", question):
        if not re.search(
            r"(?<!\d)" + re.escape(ratio[1]) + r"분의\s*" + re.escape(ratio[2]) + r"(?!\d)", quote
        ):
            durations = re.findall(r"(?<![\d.,])(\d{1,6})\s*(시간|분|초)(?!의)", quote)
            if len(durations) == 2 and durations[0][1] == durations[1][1]:
                a, b = [int(group[0]) for group in durations]
                top, bottom = int(ratio[2]), int(ratio[1])
                if a * bottom != b * top and b * bottom != a * top:
                    return True
    hours = {str(_NUMBERS.get(t, t)) for t in _HOURS.findall(question)}
    if hours and not hours.issubset(str(_NUMBERS.get(t, t)) for t in _HOURS.findall(quote)):
        return True
    years = set(_YEAR.findall(question))
    if years and not years.issubset(_YEAR.findall(title + " " + body)):
        return True
    for forward, backward in _PAIRS:
        asks_a, asks_b = bool(forward.search(question)), bool(backward.search(question))
        says_a, says_b = bool(forward.search(quote)), bool(backward.search(quote))
        if asks_a != asks_b and says_a != says_b and asks_a != says_a:
            return True
    return False


def missing_subject(question: str, title: str, body: str) -> bool:
    """Require subject evidence to overrule a refusal. Allow partial spellings and aliases."""
    match = _SUBJECT.search(question)
    if not match or match[1] in _GENERIC:
        return False
    subject = match[1].casefold()
    text = "".join((title + " " + body).casefold().split())
    if subject in text or _ALIAS.search(question):
        return False
    return not any(subject[i : i + 2] in text for i in range(len(subject) - 1))


_DATE_PART = r"(?:\d{2,4}년(?:\s*\d{1,2}월(?:\s*\d{1,2}일)?)?|\d{1,2}월(?:\s*\d{1,2}일)?|\d{1,2}일)"
_DATE_ALTERNATIVES = re.compile(rf"(?<!\d){_DATE_PART}(?:\s*(?:또는|혹은|/)\s*{_DATE_PART})+")
_PARENT = re.compile(r"(?<![가-힣])(?:아버지|어머니|부친|모친|부모)")
_CHILD_ENTRY = re.compile(
    r"^\s*(?:아들|딸|자녀|장남|장녀|차남|차녀|막내아들|막내딸)\s*[:：]\s*([가-힣]{2,12})(?=[\s(,]|$)",
    re.MULTILINE,
)


def uncertain_date(question: str, quote: str, start: int, end: int) -> bool:
    """Do not assert one branch of an unresolved date as a definite answer."""
    if not re.search(r"언제|몇\s*[년월일]|어느\s*해|날짜|일자|연도|시기|날[은이]", question):
        return False
    if (
        re.search(r"제정|시행|발효|확정|통과", question)
        and not re.search(r"예정|전망|예상|계획|발표|공개|이르면|늦어도", question)
        and re.match(r"(?:께|쯤|경|에)?\s*(?:발표|공개|예고)(?:될|할|된|한|했|됐)", quote[end:])
        and not re.search(r"제정|시행|발효|확정|통과", quote[start:end])
    ):
        return True
    for match in _DATE_ALTERNATIVES.finditer(quote):
        left, right = match.span()
        if left < end and start < right and (start > left or end < right or "/" in match[0]):
            return True
    return False


def parent_of_different_person(question: str, title: str, body: str, quote: str) -> bool:
    """A parent's row is relative to the entry owner, not to a child listed in it."""
    if not _PARENT.search(question) or not re.match(
        r"^\s*(?:아버지|어머니|부친|모친|부모)\s*[:：]", quote
    ):
        return False
    if not title or title in question:
        return False
    return any(
        re.search(r"(?<![가-힣])" + re.escape(child) + r"(?:의|은|는|이|가)?(?:\s|$)", question)
        for child in _CHILD_ENTRY.findall(body)
    )


def named_recipient(question: str, quote: str) -> bool:
    """Match the named agent of an active question to a passive investment or award."""
    subject = re.match(r"^\s*(\w{2,20})[이가]\s+(투자|지원|후원|추천|선정)한\s+", question)
    if not subject or re.search(r"아닌|아니|않|못|계획|예정|오보|취소|거절|철회|추정|정정", quote):
        return False
    return bool(
        re.search(
            r"(?<!\w)"
            + re.escape(subject[1])
            + r"(?:\([^()\n]{1,40}\))?(?:의|으로부터|로부터|에게서)\s+"
            + subject[2]
            + r"[을를]\s*받(?:았|은|는|고|아|게\s*됐)",
            quote,
        )
    )


def relation_supported(question: str, quote: str, answer: str, *, title: str = "") -> bool:
    """Prefer statements of birth or foundation to nationality or a later office holder."""
    previous = re.match(r"^([가-힣]{2,4})의\s*(?:기존|과거|예전|이전)\s*(?:직업|직책)", question)
    if (
        previous
        and (previous[1] in title or previous[1] in quote)
        and re.search(
            r"(?<!\w)(?:" + previous[1] + r"|" + previous[1][0] + r"\s*씨)[은는이가]\s", quote
        )
        and re.search(
            r"(?:이전에는|전에는|전에|과거에|당시)\s+"
            + re.escape(answer)
            + r"(?:으)?로\s*(?:일했|근무|활동|재직)",
            quote,
        )
        and not re.search(r"아니|않|거짓|자칭|허위|정정|추측", quote)
    ):
        return True
    if numbered_office(question, quote):
        return True
    # A bare field such as "father" does not identify whose relation is being asked about.
    label, mark, value = quote.replace("：", ":").partition(":")
    if (
        mark
        and len(label.split()) >= 2
        and len(label) <= 45
        and value.strip().startswith(answer)
        and question.replace("의 ", " ").startswith(label.strip())
    ):
        return True
    # An explicit neighbouring landmark is stronger than an unrelated
    # article headword that happens to name a station.
    if link := re.search(
        r"([\w ]{3,36}?)(?:과|와|에서)\s*(?:가까운|가장 가까운|인접한)\s*(역|정류장|공항|항구)",
        question,
    ):
        anchor = link[1].strip()
        if (
            len(anchor) < 3
            or not answer.endswith(link[2])
            or "가장" in link[0]
            or re.search(r"아닌|비교|이전", question)
        ):
            return False
        return bool(
            re.search(
                re.escape(anchor) + r"\s*[(（]\s*" + re.escape(answer) + r"\s+인접\s*[)）]", quote
            )
        )
    if (
        re.search(r"첫\s*활동\s*(?:시기|일자)|최초\s*활동\s*시기", question)
        and re.fullmatch(r"\d{4}년\s*\d{1,2}월(?:\s*\d{1,2}일)?", answer)
        and re.search(
            re.escape(answer)
            + r"[^.!?\n]{0,48}첫\s*(?:활동|정식\s*공연|라이브\s*공연|공연|출전|경기|방송)",
            quote,
        )
        and not re.search(r"이후|이전|처음으로는|예정|계획|취소|아니|않았|복귀|재결성|다시", quote)
    ):
        return True
    if (
        re.search(r"(?:이|가)\s*(?:있는|나오는|나온)\s*곳(?:은|이|[?？])", question)
        and len(answer) >= 2
        and not re.search(r"않|못|아니|없는", quote)
        and re.search(re.escape(answer) + r"에서\s*(?:나온|나오는|흘러나|발견|채취)", quote)
    ):
        return True
    if not re.search(r"[가-힣A-Za-z]", answer):
        return False
    if re.search(r"고향|출생지|태어난\s*(?:곳|도시|지역)", question):
        return bool(re.search(re.escape(answer) + r"\s*에서\s*(?:태어|출생|났다)", quote))
    if re.search(r"초대\s*(?:왕|국왕|황제|군주|대통령|대표|감독|회장|총리)", question):
        return bool(
            re.search(r"초대|제\s*1대|창단", quote)
            or re.search(
                re.escape(answer) + r"(?:이|가|는|은)\s+[^.?!]{0,65}(?:창시|건국|개국|세웠다)",
                quote,
            )
        )
    return False
