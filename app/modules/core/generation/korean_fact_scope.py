"""Conservative checks on geographic, temporal and relational scope in a quotation."""

import re
import unicodedata

from .korean_calendar_evidence import lifespan_year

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


_VALUE_REQUEST = re.compile(
    r"(?:길이|면적|높이|지름|깊이|넓이|파장|주파수|밀도|농도|온도|부피|무게|질량|압력|속력|속도)"
    r"[은는이가]?\s*(?:(?:얼마(?:인가요?|입니까|야|인지)?|몇\s*[가-힣a-zA-Z㎝㎞㎏]{1,10})\s*)?[?？]?$"
)
_COMPARATIVE = re.compile(
    r"보다(?:는)?\s*[^.!?。]{0,24}(?:길|짧|높|낮|넓|좁|깊|얕|크|작|빠르|느리|무겁|가볍)"
)


def distance_bound(question: str, answer: str) -> tuple[str, bool, int] | None:
    """Compare only explicit units. Keep the emitted text and its offsets untouched."""
    request = re.search(
        r"(최대|최소|가장\s*먼)\s*몇\s*(㎞|km|㎝|cm|m)(?![A-Za-z/²³])", question, re.I
    )
    value = re.fullmatch(r"(\d{1,7})\s*(㎞|km|㎝|cm|m)", answer, re.I)
    if not request or not value or re.search(r"최대.*최소|최소.*최대", question):
        return None
    units = [unicodedata.normalize("NFKC", text).lower() for text in (request[2], value[2])]
    return request[1], units[0] == units[1], request.start()


def _comparison_without_value(question: str, answer: str) -> bool:
    """A comparison alone does not quantify a property. Preserve relative and verbal measures."""
    return bool(
        _VALUE_REQUEST.search(question.rstrip())
        and not re.search(r"보다|비교|차이|어느\s*(?:쪽|것)|얼마나\s*더", question)
        and _COMPARATIVE.search(answer)
        and not re.search(
            r"\d|배(?:로|가|만큼|이다|[.,\s]|$)|절반|반절|분의|갑절|"
            r"(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|[일이삼사오육칠팔구십백천만]{1,16})\s*"
            r"(?:미터|센티|그램|킬로|톤|도|헤르츠)",
            answer,
        )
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


def _different_event(
    question: str, answer: str, before: str, after: str, quote: str, title: str
) -> bool:
    if re.search(r"각각|비교|차이|이전에는|처음에는|어머니의|아버지의", question):
        return False
    # An article may report a later cause in its title. Require the cause
    # attached to the event, not merely a matching location or person.
    cause = re.match(r"^([가-힣]{2,10})\s+때문에\s+", question)
    if cause and cause[1] not in quote and re.search(r"[가-힣]{2,}하자\s", before):
        return True
    return (
        _other_timeline(question, answer, before, after, quote)
        or _other_person(question, answer, before, after, quote)
        or _other_subject(question, answer, after, quote, title)
        or _other_action(question, answer, after, quote)
    )


def _other_timeline(question: str, answer: str, before: str, after: str, quote: str) -> bool:
    # A period of service cannot establish the particular year of an event.
    if (
        re.search(r"해는|무슨\s*해|몇\s*년도|어느\s*해|연도는", question)
        and not re.search(r"재임|재직|재위|임기|기간|부터|까지", question)
        and re.fullmatch(r"\d{3,4}년?\s*[-~∼–]\s*\d{3,4}년?", answer)
        and re.match(r"\s*(?:재임|재직|재위|임기)", after)
    ):
        return True
    # In a causative clause a date can describe the fall of a different state.
    subject = re.match(r"^([가-힣]{2,16})[이가은는]\s*언제\s*(?:패망|멸망)(?!시)", question)
    if (
        subject
        and subject[1] not in quote
        and re.match(r"(?:에)?\s*(?:멸망|패망)시(?:킨|켰|키)", after)
    ):
        return True
    if (
        "건국" in question
        and "건국" not in quote
        and re.search(r"입헌군주국|입헌군주제|정권\s*교체|개헌|체제\s*전환|왕조\s*교체", quote)
        and not re.search(r"헌법|입헌|군주|정권|왕조", question)
    ):
        return True
    # An incidental year in a list (e.g. the launch of a programme) is
    # not the date when a municipality acquired its current status.
    if (
        re.search(r"(?:광역시|특별시|특별자치시|특별자치도)[이가]\s*(?:되|돼|됐)", question)
        and re.search(r"언제|몇\s*년", question)
        and not re.search(r"승격|개칭|출범|변경|전환|발족|독립|설치|[이가]\s*되었", quote)
        and re.search(r"(?:광역시|특별시|특별자치시|특별자치도)\s*[:：]", quote)
    ):
        return True
    if lifespan_year(question, answer, before, after):
        return True
    # A new incumbent's election does not date the predecessor's accession.
    return bool(
        re.search(r"(?:대통령|총리|회장|시장|감독)(?:이|가)\s*(?:되었|된|됐)", question)
        and not re.search(r"후임|후계자|전임", question)
        and (subject := re.match(r"^\s*([가-힣]{2,16})[은는이가]\s", question))
        and not re.search(
            re.escape(subject[1])
            + r"(?:은|는|이|가)\s*(?:\d{1,3}%\s*득표로\s*)?(?:취임|당선|선출)",
            after.split(".", 1)[0][:100],
        )
        and re.fullmatch(r"\d{4}년(?:\s*\d{1,2}월(?:\s*\d{1,2}일)?)?", answer)
        and re.match(
            r"[^.!?\n]{0,48}(?:그의|자신의)\s*(?:후임|후계자)[^.!?\n]{1,56}(?:취임|당선|선출)",
            after,
        )
    )


def _other_person(question: str, answer: str, before: str, after: str, quote: str) -> bool:
    # A coordinated pair without an ordering is not a single winner or predecessor.
    if (
        re.search(r"중(?:에|에서)?\s*(?:먼저|나중에|가장\s*먼저)", question)
        and re.search(r"사람|인물|누구|자는", question)
        and re.fullmatch(r"[가-힣]{2,16}[와과]\s+[가-힣]{2,16}", answer)
        and not re.search(r"동시|함께|나란히|공동|여럿|모두|먼저|나중", quote)
    ):
        return True
    # "Started with A and changed to B" makes A the predecessor of B.
    office_change = re.search(
        r"(감독|대표|회장|장관)[을를]\s+([가-힣 ]{2,32}?)(?:으)?로\s+(?:바꿨|교체)", after
    )
    if (
        office_change
        and re.search(r"(?:새\s+)?" + office_change[1] + r"\s*$", before)
        and re.match(r"[와과]\s+[^.!?\n]{1,30}시작", after)
        and re.search(
            re.escape(office_change[2]) + r"\s+" + office_change[1] + r"\s+(?:이후|다음|후임)",
            question,
        )
    ):
        return True
    # A biographical lead alone does not attribute a particular remark.
    if (
        re.search(
            r"(?:겠다고|라고|하자고|한다고|했다고)\s*(?:발언한|말한|주장한|밝힌|제안한)", question
        )
        and re.search(r"누구|사람|인물|발언자", question)
        and not re.search(
            r"말했|말한|발언|주장|제안|밝혔|밝힌|전했|강조|지적|설명|고\s*했|라고|[“”\"]", quote
        )
    ):
        return True
    # Adjacent job titles are not interchangeable, even for the same individual.
    office = r"(대통령|총리|주석|국왕|황제|시장|도지사|의장|회장)"
    requested = re.search(office + r"[은는이가]?\s*누구", question)
    stated = re.match(r"\s+" + office + r"(?:[은는이가의]|[,.\s])", after)
    if requested and stated and requested[1] != stated[1] and requested[1] not in quote:
        return True
    if (
        re.search(r"(?:제\s*\d+대|초대)\s*(?:중앙\s*)?정부[는은이가]?\s*누구", question)
        and answer.endswith("정부")
        and re.match(r"[을를]\s*(?:수립|설치|구성)", after)
    ):
        return True
    return bool(
        re.search(
            r"의\s*(?:아들|딸|자녀|장남|장녀)(?:은|는|이|가|의 이름은)\s*(?:누구|무엇|[?？])",
            question,
        )
        and re.search(r"(?:아버지|어머니|부친|모친)(?:인|은|는)?\s+$", before)
        and not re.search(r"(?:아들|딸|자녀|장남|장녀)(?:인|이[다며]|로)", after[:24])
    )


def _other_subject(question: str, answer: str, after: str, quote: str, title: str) -> bool:
    def missing(subject: re.Match[str] | None) -> bool:
        return bool(subject and subject[1] not in title and subject[1] not in quote)

    family = re.match(
        r"^([\w ]{2,30}?)의\s+(?:OS\s*|운영\s*체제\s*)?(?:계열|분류|종류)[은는이가]", question
    )
    if answer == title and missing(family) and re.search(r"말한다|뜻한다|가리킨다|의미한다", quote):
        return True
    rename = re.match(r"^([가-힣]{2,12})[이가은는]\s*(?:이름|명칭|국호)[을를]?\s*바", question)
    if missing(rename) and re.match(
        r"\s*[\w ]{2,28}(?:으)?로\s*(?:이름|명칭|국호)[을를]?\s*바", after
    ):
        return True
    # A bare list of causes needs a matching topic in the heading or sentence.
    subject = re.fullmatch(
        r"([가-힣]{2,12})의\s+(?:주된|주요|일반적인)\s+원인(?:은|이)\s*(?:무엇|뭐)(?:인가요?|입니까)?[?？]?",
        question.strip(),
    )
    if missing(subject) and re.match(r"^\s*(?:일반적인|흔한|주요|주된)\s*원인", quote):
        return True
    if (
        re.search(r"(?:책|작품|소설|영화)(?:의)?\s*제목", question)
        and not re.search(r"별명|별칭|애칭", question)
        and re.match(r"(?:이?라는|이?란)\s*(?:별명|별칭|애칭)", after)
    ):
        return True
    return bool(
        re.search(r"상징하는\s*(?:색|색상|색깔)|상징색", question)
        and not re.search(r"국기|깃발|로고|문장|상징물", question)
        and re.search(r"국기|깃발|로고|문양", title + " " + quote)
        and not re.search(r"상징|대표색|대표하는|의미", quote)
    )


def _other_action(question: str, answer: str, after: str, quote: str) -> bool:
    if (
        re.search(r"(?:거리|길이)[는가은이]?\s*(?:얼마|몇\s*(?:미터|km)|[?？])", question)
        and not re.search(r"시간|소요|걸리|차로|몇\s*분|도보", question)
        and re.fullmatch(
            r"(?:(?:차량|자동차|도보|차)(?:으)?로\s*)?\d+\s*(?:분|시간)\s*거리", answer
        )
    ):
        return True
    if re.search(r"(?:대회|회의|행사|축제|공연)에서\s+자기소개", question):
        if not re.search(r"자기\s*소개|자신을\s*소개|본인을\s*소개", quote):
            return True
        if re.search(r"인터뷰에서\s+자기\s*소개", quote) and not re.search(r"인터뷰", question):
            return True
    # A destination, police precinct or neighbouring station does not prove
    # that the named passengers actually got off the train there.
    if (
        re.search(r"(?:내린|하차한)\s*역(?:의|은|이|\s)", question)
        and not re.search(r"내렸|내리|내린|내려|하차", quote)
        and re.match(r"(?:경찰서|구청|시청|병원|소방서|학교)", after)
    ):
        return True
    if (
        re.search(r"(?:본관|관향)(?:은|이|의 위치는)\s*(?:어디|무엇|[?？])", question)
        and not re.search(r"본관|관향|본향|본적으로", quote)
        and re.match(r"(?:에|으로|로)\s*(?:정착|이주|옮겨|망명)", after)
    ):
        return True
    if (
        re.search(
            r"[이가]\s*(?:받은|수령한|수취한)\s+[^?]{0,12}(?:요금|수수료|보수|급여)", question
        )
        and re.search(r"요금|수수료|보수|급여", quote)
        and not re.search(r"받|수령|수취|징수|지급|지불|납부|지출|에게", quote)
    ):
        return True
    return bool(
        re.search(r"실질적|실제로", question)
        and re.search(r"운행|영업|운영|가동|서비스", question)
        and re.search(r"형식상|서류상|명목상|법인\s*등기", quote)
        and not re.search(r"개통|개시|개업|개장|운행|운영|영업|가동|서비스", quote)
    )


def _limited_example(question: str, quote: str, title: str, after: str) -> bool:
    """Do not generalize a particular season or use a geographic boundary as a ranking."""
    if (
        re.match(r"^\s*\d{4}년\s+", title)
        and re.search(r"시즌|리그|대회|축제|박람회", title)
        and re.search(r"언제\s*(?:열리|개최되|시작되|시작하|진행되)", question)
        and not re.search(
            r"\d|이번|당시|올해|작년|지난|그해|최초|처음|최근|다음|열렸|되었", question
        )
        and re.search(r"\d{1,2}월\s*\d{1,2}일", quote)
        and re.search(r"되었다|됐다|하였다|했다|열렸다", quote)
        and not re.search(r"매년|해마다|통상|일반적|보통|매회|매\s*시즌", quote)
    ):
        return True
    return bool(
        re.search(r"가장|제일|최대|최소", question)
        and re.search(r"면적|넓[은이]|큰\s*(?:나라|국가|도시)", question)
        and re.match(r"(?:까지|부터|에서|에\s*이르)", after)
        and re.search(r"[동서남북]쪽(?:으로|은|는)", quote)
        and not re.search(r"면적|넓[은이]|가장|제일|최대|최소|제곱|㎢|km²|km2", quote)
    )


def vague_count(question: str, answer: str) -> bool:
    """A qualitative amount cannot establish the exact count being asked for."""
    if not re.search(r"몇\s*(?:번|회|명|건|개|대|마리|곳)(?!째)|(?:총|전체)\s*횟수", question):
        return False
    if re.search(r"대략|얼추|약\s*몇|몇\s*번(?:째|\s*정도)", question):
        return False
    return bool(
        re.search(r"(?:수많|여러|무수|다수|셀 수 없|숱한|많은|수차례)", answer)
        and not re.search(r"\d|[한두세네다섯여섯일곱여덟아홉열]+\s*(?:번|회|명|건|개|대|마리|곳)", answer)
    )


def superseded_value(question: str, quote: str, start: int) -> bool:
    """Reject an old threshold when an explicit policy change replaces it."""
    if not re.search(r"내년|앞으로|변경\s*후|개정\s*후|새\s*기준", question):
        return False
    if re.search(r"기존|이전|과거|비교|차이|변경\s*전", question):
        return False
    before = quote[:start].split(". ")[-1]
    after = quote[start:].split(". ")[0]
    return bool(
        re.search(r"기존에는|종전에는|이전에는|과거에는", before)
        and not re.search(r"앞으로는|내년부터|변경한 뒤|개정 후", before)
        and re.search(r"(?:지만|으나|반면)[, ]*(?:앞으로는|내년부터|개정 후|변경한 뒤)", after)
    )


def unsupported_scope(question: str, answer: str, quote: str, start: int, title: str) -> bool:
    """Check whether the selected mention covers the requested population and relation."""
    if vague_count(question, answer) or superseded_value(question, quote, start):
        return True
    distance = distance_bound(question, answer)
    if distance and (
        not distance[1] or (distance[0] == "최소" and re.search(r"\d\s*[~∼–]\s*$", quote[:start]))
    ):
        return True
    concept = re.fullmatch(
        r"\s*([가-힣 ]{2,35}?)(?:이란|란)\s*무엇(?:인가요?|입니까)?\s*[?？]?\s*", question
    )
    if (
        concept
        and (answer == concept[1] or answer.endswith(" " + concept[1]))
        and re.match(
            r"[이가은는]\s*(?:성립|발생|시작|종료|체결|발견|등장|존재)",
            quote[start + len(answer) :],
        )
    ):
        # Reporting an occurrence of the term does not explain what it means.
        return True
    if _limited_example(question, quote, title, quote[start + len(answer) :]):
        return True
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
    if _different_event(
        question, answer, quote[:start], quote[start + len(answer) :], quote, title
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

    if _comparison_without_value(question, answer):
        return True

    # A count alone cannot quantify a named physical property.
    if re.search(
        r"(밀도|농도|온도|부피|무게|압력|속력)(?:는|은|가|이)?\s*(?:무엇|얼마|몇|[?？])", question
    ) and re.fullmatch(r"\d[\d.,]*\s*(?:개|명|종|가지|대|곳)", answer):
        return True

    return bool(
        re.search(r"어느\s*나라|기원지|발상지", question)
        and not re.search(r"제외|아닌|빼고|않", question)
        and re.match(
            r"인?(?:,\s*[가-힣]{2,10}인){0,3}(?:을|를)\s*(?:제외|뺀)", quote[start + len(answer) :]
        )
    )
