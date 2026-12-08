"""Published S&P 500 earnings vintages. HTTP reads never collect upstream data."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import ssl
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pypdf
import truststore
from pypdf.errors import PdfReadError

from app.research_equity_sources import archive, publish_artifact, read_artifact
from app.research_local_data import hedge_board_data_root
from app.research_us_mag7 import parse_mag7_topic

SOURCE_URL = "https://www.factset.com/earningsinsight"
ARCHIVE_URL = "https://go.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_{}.pdf"
ARTIFACT = "sources/us_earnings"
_LOCK = asyncio.Lock()
_LOG = logging.getLogger(__name__)
_PERIOD = r"(?:Q\s*[1-4]\s*20\d{2}|CY\s*20\d{2})"
_NUMBER = r"[+\-−]?\s*\d+(?:\.\d+)?"
_MONTH_DAY = (
    r"(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+\d{1,2}"
)
_SECTORS = (
    "Communication Services|Consumer Discretionary|Consumer Staples|Energy|Financials|"
    "Health Care|Industrials|Information Technology|Materials|Real Estate|Utilities"
)
_SECTOR_ZH = {
    "Communication Services": "通信服务",
    "Consumer Discretionary": "可选消费",
    "Consumer Staples": "必选消费",
    "Energy": "能源",
    "Financials": "金融",
    "Health Care": "医疗保健",
    "Industrials": "工业",
    "Information Technology": "信息技术",
    "Materials": "材料",
    "Real Estate": "房地产",
    "Utilities": "公用事业",
}
_SECTOR_NUMBER = r"[+\-−]?\s*\d+(?:\s*\d+)?(?:\.\s*\d+)?"


def _text(content: bytes) -> str:
    pdf = pypdf.PdfReader(io.BytesIO(content))
    if len(pdf.pages) > 90:
        raise ValueError("Unexpected earnings report length")
    return " ".join(" ".join((page.extract_text() or "").split()) for page in pdf.pages)


def _match(pattern, text):
    match = re.search(pattern, text, re.I)
    return match[1].strip() if match else None


def _number(pattern, text):
    raw = _match(pattern, text)
    return float(raw.replace(" ", "").replace("−", "-")) if raw is not None else None


def _period_code(text):
    return re.sub(r"\s+", "", text.upper()) if text else None


def _reported_growth(text, metric):
    match = re.search(rf"{metric}\s+(growth|decline|decrease)\s+of\s+({_NUMBER})\s*%", text, re.I)
    if match is None:
        return None
    value = float(match[2].replace(" ", "").replace("−", "-"))
    return value if match[1].lower() == "growth" else -abs(value)


def _calendar_day(month_day, report_day):
    candidate = datetime.strptime(f"{month_day} {report_day.year}", "%B %d %Y").date()
    return candidate if candidate <= report_day else candidate.replace(year=candidate.year - 1)


def _compact_number(raw):
    """FactSet PDF extraction sometimes inserts spaces inside a number (``6 9.2``)."""
    return float(re.sub(r"\s+", "", raw).replace("−", "-"))


def _sector_insights(text):
    """Extract sector figures explicitly printed in the report body.

    The report only prints a subset of sector values in prose.  Missing sectors
    remain absent instead of being inferred from the index-level scorecard.
    """
    rows = {}
    names = {name.casefold(): name for name in _SECTOR_ZH}

    def row(name):
        name = names[name.casefold()]
        return rows.setdefault(name, {"sector": name, "sectorZh": _SECTOR_ZH[name]})

    sector = rf"({_SECTORS})"
    for match in re.finditer(
        rf"(?:The\s+)?{sector}\s+sector\s+(?:reported|is\s*report\s*ing)"
        rf"[^.]{{0,260}}?earnings growth rate[^.]{{0,120}}?\bat\s*({_SECTOR_NUMBER})%",
        text,
        re.I,
    ):
        row(match[1])["earningsGrowthPct"] = _compact_number(match[2])
    for match in re.finditer(
        rf"(?:The\s+)?{sector}\s+sector\s+(?:reported|is\s*report\s*ing)"
        rf"[^.]{{0,260}}?revenue growth rate[^.]{{0,120}}?\bat\s*({_SECTOR_NUMBER})%",
        text,
        re.I,
    ):
        row(match[1])["revenueGrowthPct"] = _compact_number(match[2])
    for match in re.finditer(
        rf"(?:The\s+)?{sector}\s*\(({_SECTOR_NUMBER})%\)\s+sector\s+"
        rf"(?:is\s*report\s*ing|reported)[^.]{{0,220}}?actual (earnings|revenues) and estimated",
        text,
        re.I,
    ):
        field = "earningsSurprisePct" if match[3].lower() == "earnings" else "revenueSurprisePct"
        row(match[1])[field] = _compact_number(match[2])
    for match in re.finditer(
        rf"(?:blended\s+)?(earnings|revenue)\s+growth\s+rate\s+for\s+"
        rf"(?:the\s+)?{sector}\s+sector\s+(?:has|have)\s+(?:increased|decreased)\s+"
        rf"to\s*({_SECTOR_NUMBER})%\s+from\s*({_SECTOR_NUMBER})%",
        text,
        re.I,
    ):
        metric = match[1].lower()
        item = row(match[2])
        current = _compact_number(match[3])
        item.setdefault(f"{metric}GrowthPct", current)
        item[f"{metric}RevisionPct"] = current
        item[f"{metric}PriorPct"] = _compact_number(match[4])
    return list(rows.values())


def _aggregate_surprise(text, metric, key):
    match = re.search(
        rf"In aggregate, companies are reporting {metric} that are ({_SECTOR_NUMBER})% "
        rf"(above|below) (?:the )?(?:estimates|expectations), which is [^.]*?"
        rf"(?:below|above|equal to) the 5-year average (?:of |\(\+?)({_SECTOR_NUMBER})%\)? "
        rf"and (?:below|above|equal to) the 10-year average (?:of |\(\+?)({_SECTOR_NUMBER})%\)?\.",
        text,
        re.I,
    )
    if match is None:
        match = re.search(
            rf"In aggregate, companies are reporting {metric} that are ({_SECTOR_NUMBER})% "
            rf"(above|below) (?:the )?(?:estimates|expectations)\.\s+This surprise percentage is "
            rf"[^.]*?(?:below|above|equal to) the 5-year average \(\+?({_SECTOR_NUMBER})%\), "
            rf"and [^.]*?(?:below|above|equal to) the 10-year average \(\+?({_SECTOR_NUMBER})%\)\.",
            text,
            re.I,
        )
    if not match:
        return {}
    return {
        f"{key}SurprisePct": abs(_compact_number(match[1]))
        * (-1 if match[2].lower() == "below" else 1),
        f"{key}Surprise5yAvgPct": _compact_number(match[3]),
        f"{key}Surprise10yAvgPct": _compact_number(match[4]),
    }


def parse_factset_report(pdf: bytes, *, source_url=SOURCE_URL):
    text = (
        re.sub(r"\s+", " ", _text(pdf))
        .replace("12 -month", "12-month")
        .replace("12- month", "12-month")
    )
    front_matter = text[:4000]
    issue = (
        _match(rf"EARNINGS INSIGHT\s+({_MONTH_DAY}, 20\d{{2}})", front_matter)
        or _match(
            rf"({_MONTH_DAY}, 20\d{{2}})\s+Key Metrics", front_matter
        )
        or _match(
            rf"jbutters@factset\.com\s+({_MONTH_DAY}, 20\d{{2}})\s+Media Questions",
            front_matter,
        )
    )
    if not issue or "S&P 500" not in text:
        raise ValueError("Unrecognised Earnings Insight issue")
    report_day = datetime.strptime(issue, "%B %d, %Y").date()
    # PDF paragraphs can contain repeated figures about other periods or sectors.
    # Constrain each extraction to its named metric or its own forecast sentence.
    front = text[:5000]
    period = _period_code(_match(rf"For\s+({_PERIOD})\s*\(with\s+\d+(?:\.\d+)?%\s+of", front))
    scorecard = {
        "period": period,
        "reportingPct": _number(
            r"with (\d+(?:\.\d+)?)% of (?:the )?S&P 500 companies reporting", front
        ),
        "epsBeatPct": _number(
            r"(\d+(?:\.\d+)?)% of (?:the )?S&P 500 companies "
            r"(?:have|has) reported a positive EPS surprise",
            front,
        ),
        "revenueBeatPct": _number(
            r"(\d+(?:\.\d+)?)% of (?:the )?S&P 500 companies "
            r"(?:have|has) reported a positive revenue surprise",
            front,
        ),
    }
    scorecard.update(_aggregate_surprise(text, "earnings", "earnings"))
    scorecard.update(_aggregate_surprise(text, "revenues", "revenue"))
    blended = re.search(
        rf"Earnings Growth:\s*For\s+({_PERIOD}),\s*the blended[^•]{{0,130}}? "
        rf"(growth|decline) rate for the S&P 500 is\s*({_NUMBER})%",
        front,
        re.I,
    )
    if blended and period == _period_code(blended[1]):
        val = float(blended[3].replace(" ", "").replace("−", "-"))
        scorecard["blendedEarningsGrowthPct"] = (
            -abs(val) if blended[2].lower() == "decline" else val
        )
    # This section's prose supplies future periods, actual/estimate blends,
    # forward multiples and revisions. Chart headings alone carry no values.
    start = re.search(r"Forward Estimates\s*&\s*Valuation\s+Quarterly Guidance", text, re.I)
    narrative = text[start.start() :] if start else text
    growth = {}
    for match in re.finditer(
        rf"For\s+({_PERIOD}),\s*analysts are (?:projecting|expecting|predicting|calling for)"
        r"\s+(.{1,240}?)(?:\.(?=\s|$)|;)",
        narrative,
        re.I,
    ):
        key = _period_code(match[1])
        earnings = _reported_growth(match[2], "earnings")
        revenue = _reported_growth(match[2], "revenue")
        if earnings is not None or revenue is not None:
            growth[key] = {
                "period": key,
                "earningsGrowthPct": earnings,
                "revenueGrowthPct": revenue,
            }
    blend_sentence = re.search(
        r"For the (first|second|third|fourth) quarter, S&P 500 companies are reporting "
        r"year-over-year (growth|declines?) in earnings of [^%]{1,12}% and "
        r"(?:year-over-year )?(growth|declines?) in revenues of ([+\-−\d.]+)%",
        narrative,
        re.I,
    )
    if (
        blend_sentence
        and period
        and period[1]
        == str(("first", "second", "third", "fourth").index(blend_sentence[1].lower()) + 1)
    ):
        revenue = float(blend_sentence[4].replace("−", "-"))
        scorecard["blendedRevenueGrowthPct"] = (
            -abs(revenue) if blend_sentence[3].lower().startswith("declin") else revenue
        )

    forward = re.search(
        r"The forward 12-month P/E ratio for the S&P 500 is ([\d. ]+?)\.\s+"
        r"This P/E ratio is (.{1,180}?)(?:\.(?=\s|$))",
        front,
        re.I,
    )
    valuation = {}
    if forward:
        valuation = {
            "forward12mPe": float(forward[1].replace(" ", "")),
            "forward12mPe5yAverage": _number(
                r"5-year average (?:of |\()([\d ]+\.[\d ]+)", forward[2]
            ),
            "forward12mPe10yAverage": _number(
                r"10-year average (?:of |\()([\d ]+\.[\d ]+)", forward[2]
            ),
        }
    else:
        # Some covers publish the ratio in a single sentence or add a close-date qualifier.
        stated_forward = _number(
            r"The forward 12-month P/E ratio for the S&P 500 is ([\d ]+\.[\d ]+|\d+)(?=[., ()])",
            front,
        )
        if stated_forward is not None:
            valuation["forward12mPe"] = stated_forward
    valuation["trailing12mPe"] = _number(
        r"trailing 12-month P/E ratio (?:for the S&P 500 )?is (\d+\.\d+)", narrative
    )
    guidance = {}
    guide = re.search(
        rf"Earnings Guidance:\s*For\s+({_PERIOD}),\s*(\d+)\s+S&P 500 companies "
        r"have issued negative EPS guidance and (\d+)\s+S&P 500 companies "
        r"have issued positive EPS guidance",
        front,
        re.I,
    )
    if guide:
        guidance = {
            "period": _period_code(guide[1]),
            "negativeCount": int(guide[2]),
            "positiveCount": int(guide[3]),
            "totalCount": int(guide[2]) + int(guide[3]),
        }

    revisions = []
    revision = re.search(
        rf"Since the end of the [a-z]+ quarter \(({_MONTH_DAY})\),\s*[^%]{{1,170}}% "
        rf"while the forward 12-month EPS estimate has (increased|decreased) by\s*({_NUMBER})%",
        narrative,
        re.I,
    )
    if not revision:
        revision = re.search(
            rf"Since ({_MONTH_DAY}),\s*the forward 12-month EPS estimate has "
            rf"(increased|decreased) by\s*({_NUMBER})%",
            narrative,
            re.I,
        )
    if revision:
        revisions.append(
            {
                "period": "forward12m",
                "direction": revision[2].lower(),
                "changePct": abs(float(revision[3].strip())),
                "baselineDate": _calendar_day(revision[1], report_day).isoformat(),
            }
        )
    if not growth and valuation.get("forward12mPe") is None:
        raise ValueError("Earnings report layout did not yield a forecast or valuation")
    return {
        "reportDate": report_day.isoformat(),
        "sourceUrl": source_url,
        "scorecard": scorecard,
        "valuation": valuation,
        "guidance": guidance,
        "growth": list(growth.values()),
        "sectorInsights": _sector_insights(text),
        "mag7Comparison": parse_mag7_topic(text),
        "revisions": revisions,
    }


def reproject_archived_reports(doc, *, strict=False):
    """Reparse existing FactSet PDFs without network access or look-ahead.

    A report is replaced only when its archived bytes match both the recorded
    SHA256 and the recorded report date.  Old reports without rawSha256 remain
    readable and unchanged.
    """
    root = hedge_board_data_root() / "raw" / "equity" / "us_earnings_factset"
    projected = []
    for old in doc.get("reports") or []:
        digest = old.get("rawSha256")
        day = old.get("reportDate")
        if not re.fullmatch(r"[0-9a-f]{64}", str(digest or "")) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}", str(day or "")
        ):
            if strict:
                raise ValueError("missing_archive_identity")
            projected.append(old)
            continue
        path = root / day[:10] / f"{digest}.bin"
        try:
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError("raw_sha256_mismatch")
            parsed = parse_factset_report(content, source_url=old.get("sourceUrl", SOURCE_URL))
            if parsed["reportDate"] != day:
                raise ValueError("raw_report_date_mismatch")
        except (OSError, ValueError, PdfReadError):
            if strict:
                raise
            projected.append(old)
            continue
        projected.append({**old, **parsed, "rawSha256": digest})
    return {**doc, "reports": projected}


def reproject_us_earnings():
    """Persist a verified, offline re-projection of the existing artifact."""
    old = read_artifact(ARTIFACT)
    if not old.get("reports"):
        return old
    projected = reproject_archived_reports(old, strict=True)
    if read_artifact(ARTIFACT) != old:
        raise RuntimeError("earnings_artifact_changed_during_reprojection")
    projected["schemaVersion"] = 4
    projected["projectionVersion"] = "factset-sector-insights-v2"
    projected["projectionCheckedAt"] = datetime.now(UTC).isoformat()
    publish_artifact(ARTIFACT, projected)
    return projected


def _delta(current, prior, field):
    if current.get(field) is None or prior.get(field) is None:
        return None
    return float(Decimal(str(current[field])) - Decimal(str(prior[field])))


def _merge_revisions(reports):
    result = []
    for current, previous in zip(reports, reports[1:], strict=False):
        old = {row["period"]: row for row in previous.get("growth", [])}
        for row in current.get("growth", []):
            prior = old.get(row["period"])
            if prior is not None:
                result.append(
                    {
                        "period": row["period"],
                        "fromReportDate": previous["reportDate"],
                        "toReportDate": current["reportDate"],
                        "earningsGrowthChangePp": _delta(row, prior, "earningsGrowthPct"),
                        "revenueGrowthChangePp": _delta(row, prior, "revenueGrowthPct"),
                    }
                )
    return result


def read_us_earnings():
    # GET is an atomic read of the published projection. Offline re-projection
    # is an explicit operator action via reproject_us_earnings().
    doc = read_artifact(ARTIFACT)
    reports = doc.get("reports") or []
    status = doc.get("status", "no_data")
    if not reports and status == "ready":
        status = "no_data"
    if reports and datetime.now(UTC).date() - date.fromisoformat(
        reports[0]["reportDate"]
    ) > timedelta(days=14):
        status = "stale"
    return {
        "status": status,
        "sourceUrl": SOURCE_URL,
        "fetchedAt": doc.get("fetchedAt"),
        "projectionVersion": doc.get("projectionVersion"),
        "projectionCheckedAt": doc.get("projectionCheckedAt"),
        "reports": reports,
        "revisions": _merge_revisions(reports),
    }


async def _fetch_report(client, url, now, expected=None):
    response = await client.get(url)
    response.raise_for_status()
    report = await asyncio.to_thread(
        parse_factset_report, response.content, source_url=str(response.url)
    )
    day = report["reportDate"]
    if day > now.date().isoformat() or (expected and day != expected):
        raise ValueError("Earnings report date mismatch")
    report["rawSha256"] = await asyncio.to_thread(
        archive, "us_earnings_factset", response.content, day
    )
    return report


async def refresh_us_earnings(*, force=False):
    async with _LOCK:
        old = await asyncio.to_thread(read_artifact, ARTIFACT)
        now = datetime.now(UTC)
        attempted = old.get("attemptedAt")
        wait = timedelta(hours=12 if old.get("status") in {"ready", "partial"} else 1)
        if not force and attempted and now - datetime.fromisoformat(attempted) < wait:
            return old
        doc = {**old, "attemptedAt": now.isoformat()}
        # Keep every successful issue when the stable publisher link advances.
        vintages = {r["reportDate"]: r for r in old.get("reports", [])}
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(25, connect=10),
                follow_redirects=True,
                verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
                trust_env=True,
                headers={"User-Agent": "VariableGlobalResearch/1.0"},
            ) as client:
                latest = await _fetch_report(client, SOURCE_URL, now)
                issue = latest["reportDate"]
                if vintages and issue < max(vintages):
                    raise ValueError("Latest earnings issue regressed")
                vintages[issue] = latest
                # On first use, seed a comparison from the publisher's dated PDFs.
                # Once retained, earlier issues need no network read on later refreshes.
                for weeks in (1, 2, 3, 4):
                    if sum("rawSha256" in r for r in vintages.values()) >= 3:
                        break
                    day = date.fromisoformat(issue) - timedelta(weeks=weeks)
                    if vintages.get(day.isoformat(), {}).get("rawSha256"):
                        continue
                    try:
                        report = await _fetch_report(
                            client, ARCHIVE_URL.format(day.strftime("%m%d%y")), now, day.isoformat()
                        )
                    except (httpx.HTTPError, ValueError, PdfReadError) as exc:
                        _LOG.info(
                            "No usable historical Earnings Insight for %s: %s",
                            day,
                            type(exc).__name__,
                        )
                    else:
                        vintages[day.isoformat()] = report
            complete = (
                latest["scorecard"].get("reportingPct") is not None
                and latest["scorecard"].get("epsBeatPct") is not None
                and latest["scorecard"].get("revenueBeatPct") is not None
                and latest["valuation"].get("forward12mPe") is not None
                and bool(latest["growth"])
            )
            doc = {
                "schemaVersion": 4,
                "status": "ready" if complete else "partial",
                "attemptedAt": now.isoformat(),
                "fetchedAt": now.isoformat(),
                "reports": [vintages[d] for d in sorted(vintages, reverse=True)],
            }
        except Exception as exc:
            _LOG.warning("FactSet earnings refresh: %s", exc)
            doc.update(status="stale" if vintages else "error", error=type(exc).__name__)
        await asyncio.to_thread(publish_artifact, ARTIFACT, doc)
        return doc
