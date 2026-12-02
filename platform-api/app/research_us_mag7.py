"""FactSet 'Magnificent 7' topic parser.

This module intentionally parses only the explicit topic-of-the-week prose.  It
does not infer the other 493 companies from index totals and returns ``None``
when the report does not contain this topic.
"""

from __future__ import annotations

import re

_NUMBER = r"[+\-−]?\s*\d+(?:\s*\d+)?(?:\.\s*\d+)?"


def _number(raw: str) -> float:
    return float(re.sub(r"\s+", "", raw).replace("−", "-"))


def _match(pattern: str, text: str):
    found = re.search(pattern, text, re.I)
    return found.group(1) if found else None


def parse_mag7_topic(text: str) -> dict | None:
    """Parse a Mag 7 comparison when the report states it explicitly.

    ``text`` should be the text extracted from one FactSet PDF. Values are
    grouped as ``mag7``, ``other493`` and ``index`` so the UI cannot confuse a
    seven-company actual with the index or a 493-company blended estimate.
    """
    text = re.sub(r"\s+", " ", text).replace("“", '"').replace("”", '"')
    heading = re.search(
        r'Topic of the Week\s+"?(?:Mag|Magnificent)\s*7"?[^.]{0,150}?other 493 S&P 500',
        text,
        re.I,
    )
    if not heading:
        return None
    text = re.split(r"Copyright\s*©", text[heading.start() :], maxsplit=1, flags=re.I)[0]
    period = _match(r'"?Mag\s*7"?.{0,180}?for\s+(Q\s*[1-4]\s*20\d{2})', text)
    if not period:
        period = _match(r"(?:Magnificent\s*7).*?for\s+(Q\s*[1-4]\s*20\d{2})", text)
    if not period:
        return None
    period = re.sub(r"\s+", "", period.upper())
    mag7 = {"count": 7}
    other = {"count": 493}
    index = {}

    match = re.search(
        rf"({_NUMBER})%\s*\(({_NUMBER})\s*out\s*of\s*7\)\s*of the "
        r'"?Magnificent\s*7"? companies reported a positive EPS surprise, '
        rf"compared to\s*({_NUMBER})%\s*for all S&P 500 companies",
        text,
        re.I,
    )
    if match:
        mag7.update(epsBeatPct=_number(match[1]), epsBeatCount=int(_number(match[2])))
        index["epsBeatPct"] = _number(match[3])

    match = re.search(
        rf'earnings reported by the\s*"?Magnificent\s*7"? companies\s+'
        rf"(fell short of|exceeded) estimates by\s*({_NUMBER})%[^.]{{0,120}}?"
        rf"all S&P 500 companies have\s+(exceeded|fallen short of) estimates by\s*({_NUMBER})%",
        text,
        re.I,
    )
    if match:
        mag7["earningsSurprisePct"] = (-1 if match[1].lower().startswith("fell") else 1) * _number(
            match[2]
        )
        index["earningsSurprisePct"] = (
            1 if match[3].lower().startswith("exceeded") else -1
        ) * _number(match[4])

    match = re.search(
        rf'actual earnings growth rate for the\s*"?Magnificent\s*7"? companies.*?'
        rf"is\s*({_NUMBER})%, which is below the estimate of\s*({_NUMBER})%",
        text,
        re.I,
    )
    if match:
        mag7.update(
            actualEarningsGrowthPct=_number(match[1]),
            estimateEarningsGrowthPct=_number(match[2]),
        )

    match = re.search(
        rf"blended\s*(?:\([^)]+\)\s*)?earnings growth rate for the other 493 S&P 500 companies\s+"
        rf"has (?:increased|decreased) to\s*({_NUMBER})%\s*today from\s*({_NUMBER})%\s*on",
        text,
        re.I,
    )
    if match:
        other.update(
            blendedEarningsGrowthPct=_number(match[1]),
            priorEarningsGrowthPct=_number(match[2]),
        )
    match = re.search(
        rf"(?:lower|higher) than the blended earnings growth rate for the other 493 S&P 500 "
        rf"companies for Q\s*[1-4]\s*20\d{{2}}\s*"
        rf"\(({_NUMBER})%\)",
        text,
        re.I,
    )
    if match:
        other["blendedEarningsGrowthComparisonPct"] = _number(match[1])

    if not mag7.keys() - {"count"}:
        return None
    return {"period": period, "mag7": mag7, "other493": other, "index": index}
