"""Deterministic Korean regression fixtures. These templates are not a human quality set."""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.modules.core.evaluation.playground import Experiment, compare

# Domain, property, alternate phrasing, unit, and an intentionally undocumented property.
DOMAINS = (
    ("제품", "적재 중량", "탑재 무게", "kg", "색상"),
    ("고객지원", "보증 기간", "무상 수리 기한", "개월", "수리비"),
    ("사내규정", "휴가 일수", "휴무 기간", "일", "초과근무"),
    ("운영매뉴얼", "점검 주기", "정기 검사 간격", "일", "담당자"),
    ("공시", "분기 매출", "분기 판매액", "억원", "배당금"),
    ("연구", "실험 온도", "실험실 온도", "℃", "습도"),
)


def _topic(word: str) -> str:
    return word + ("은" if (ord(word[-1]) - ord("가")) % 28 else "는")


def bundle(number: int) -> Experiment:
    domain, field, alternate, unit, missing = DOMAINS[number % len(DOMAINS)]
    docs = []
    cases: list[dict[str, Any]] = []
    for group in range(5):
        filename = f"{domain}-{number:02d}-{group}.md"
        lines = []
        for j in range(3):
            index = group * 3 + j
            code = f"KR-{number:02d}{index:02d}"
            value = f"{(number * 31 + index * 7) % 97 + 1} {unit}"
            # Neighboring identifiers and plausible but unrelated values are distractors.
            lines.extend((f"{code} 문서 번호: {9000 + index}", f"{code} {field}: {value}"))
            question = (
                f"{code}의 {_topic(field)}?",
                f"{code} {field} 알려 주세요",
                f"{code} {_topic(alternate)}?",
            )[j]
            cases.append({"question": question, "expected": value, "source": filename})
        docs.append({"name": filename, "text": "\n".join(lines)})
        cases.append({"question": f"KR-{number:02d}{group * 3:02d} {_topic(missing)}?", "abstain": True})
    return Experiment.model_validate(
        {
            "documents": docs,
            "cases": cases,
            "pipelines": [{"search": "keyword"}, {"search": "korean", "rerank": True}],
            "fixed_context": False,
        }
    )


async def evaluate(count: int, directory: Path | None) -> int:
    if directory:
        directory.mkdir(parents=True, exist_ok=False)
    totals: dict[tuple[str, int], Counter[str]] = {}
    for n in range(count // 20):
        experiment = bundle(n)
        report = await compare(experiment)
        if directory:
            (directory / f"ko-{n:02d}.json").write_text(
                experiment.model_dump_json(indent=2, exclude_none=True), encoding="utf-8"
            )
            (directory / f"ko-{n:02d}.report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        for i, result in enumerate(report["results"]):
            for domain in (DOMAINS[n % len(DOMAINS)][0], "전체"):
                totals.setdefault((domain, i), Counter()).update(
                    {
                        key: result["summary"][key]
                        for key in (
                            "correct",
                            "answerable",
                            "abstained",
                            "unanswerable",
                            "errors",
                        )
                    }
                )
    for (name, i), stats in totals.items():
        print(
            f"{name} {chr(65 + i)}  answer+source {stats['correct']}/{stats['answerable']}  "
            f"abstentions {stats['abstained']}/{stats['unanswerable']}  errors {stats['errors']}"
        )
    return int(any(s["errors"] for s in totals.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, choices=(300, 1000), default=300)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(evaluate(args.count, args.output_dir)))
