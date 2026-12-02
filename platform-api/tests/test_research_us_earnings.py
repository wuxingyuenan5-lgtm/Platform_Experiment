import asyncio
import hashlib
from datetime import UTC, datetime

import httpx
import pytest

from app import research_us_earnings as earnings

REPORT_TEXT = """
EARNINGS INSIGHT
November 20, 2026
For Q3 2026 (with 93% of S&P 500 companies reporting actual results),
84% of S&P 500 companies have reported a positive EPS surprise and
74% of S&P 500 companies has reported a positive revenue surprise.
For Q4 2026, 36 S&P 500 companies have issued negative EPS guidance and
46 S&P 500 companies have issued positive EPS guidance.
For Q4 2026, analysts are projecting earnings growth of 28.9% and revenue growth of 14.3%.
For CY 2026, analysts are projecting earnings growth of 33.7% and revenue growth of 13.5%.
The forward 12-month P/E ratio for the S&P 500 is 17.1. This P/E ratio is below the
5-year average of 19.8 and below the 10-year average of 19.1.
The trailing 12-month P/E ratio is 22.9.
Since September 30, the forward 12-month EPS estimate has decreased by 2.5%.
"""


def test_parser_keeps_report_period_and_source(monkeypatch):
    monkeypatch.setattr(earnings, "_text", lambda _: REPORT_TEXT)
    report = earnings.parse_factset_report(
        b"synthetic", source_url="https://example.test/report.pdf"
    )

    assert report["reportDate"] == "2026-11-20"
    assert report["sourceUrl"] == "https://example.test/report.pdf"
    assert report["scorecard"]["period"] == "Q32026"
    assert report["scorecard"]["reportingPct"] == 93
    assert report["scorecard"]["epsBeatPct"] == 84
    assert report["scorecard"]["revenueBeatPct"] == 74


@pytest.mark.parametrize("byline", [
    "EARNINGS INSIGHT Author’s Note: Next edition December 5. November 20, 2026 Key Metrics",
    "John Butters jbutters@factset.com November 20, 2026 Media Questions/Requests",
])
def test_parser_accepts_archived_cover_layouts(monkeypatch, byline):
    body = REPORT_TEXT.replace("EARNINGS INSIGHT\nNovember 20, 2026", byline)
    monkeypatch.setattr(earnings, "_text", lambda _: body)
    report = earnings.parse_factset_report(b"synthetic")
    assert report["reportDate"] == "2026-11-20"
    assert report["valuation"]["forward12mPe"] == 17.1


def test_parser_keeps_signed_decline_and_does_not_cross_capture_revenue(monkeypatch):
    monkeypatch.setattr(earnings, "_text", lambda _: REPORT_TEXT)
    report = earnings.parse_factset_report(b"synthetic")

    q4 = next(row for row in report["growth"] if row["period"] == "Q42026")
    cy26 = next(row for row in report["growth"] if row["period"] == "CY2026")
    assert q4 == {
        "period": "Q42026",
        "earningsGrowthPct": 28.9,
        "revenueGrowthPct": 14.3,
    }
    assert cy26["revenueGrowthPct"] == 13.5
    assert report["revisions"][0]["direction"] == "decreased"
    assert report["revisions"][0]["changePct"] == 2.5


def test_parser_keeps_surprise_averages_within_each_metric_sentence(monkeypatch):
    text = REPORT_TEXT + """
    In aggregate, companies are reporting earnings that are 3.5% above estimates,
    which is below the 5-year average of 7.5% and below the 10-year average of 8.0%.
    In aggregate, companies are reporting revenues that are 2.2% above the estimates,
    which is above the 5-year average of 1.8% and above the 10-year average of 1.6%.
    """
    monkeypatch.setattr(earnings, "_text", lambda _: text)
    scorecard = earnings.parse_factset_report(b"synthetic")["scorecard"]
    assert scorecard["earningsSurprisePct"] == 3.5
    assert scorecard["earningsSurprise5yAvgPct"] == 7.5
    assert scorecard["earningsSurprise10yAvgPct"] == 8.0
    assert scorecard["revenueSurprisePct"] == 2.2
    assert scorecard["revenueSurprise5yAvgPct"] == 1.8
    assert scorecard["revenueSurprise10yAvgPct"] == 1.6


def test_parser_extracts_only_explicit_sector_figures(monkeypatch):
    text = REPORT_TEXT + """
    The Energy sector reported the highest (year-over-year) earnings growth rate
    of all eleven sectors at 151.2%. The Energy sector reported the second-highest
    (year-over-year) revenue growth rate of all eleven sectors at 35.9%.
    The Health Care (+13.7%) sector is reporting the largest positive (aggregate)
    difference between actual earnings and estimated earnings.
    The Information Technology (+3.1%) sector is reporting the largest positive
    (aggregate) difference between actual revenues and estimated revenues.
    The blended earnings growth rate for the Information Technology sector has increased
    to 72.7% from 63.8%.
    """
    monkeypatch.setattr(earnings, "_text", lambda _: text)
    report = earnings.parse_factset_report(b"synthetic")

    rows = {row["sector"]: row for row in report["sectorInsights"]}
    assert rows["Energy"]["earningsGrowthPct"] == pytest.approx(151.2)
    assert rows["Energy"]["revenueGrowthPct"] == pytest.approx(35.9)
    assert rows["Health Care"]["earningsSurprisePct"] == pytest.approx(13.7)
    assert rows["Information Technology"]["revenueSurprisePct"] == pytest.approx(3.1)
    assert rows["Information Technology"]["earningsRevisionPct"] == pytest.approx(72.7)
    assert "Consumer Discretionary" not in rows


def test_below_estimates_is_a_negative_surprise():
    score = earnings._aggregate_surprise(
        "In aggregate, companies are reporting earnings that are 2.5% below estimates, "
        "which is below the 5-year average of 4.0% and below the 10-year average of 3.0%.",
        "earnings",
        "earnings",
    )
    assert score["earningsSurprisePct"] == -2.5
    assert score["earningsSurprise5yAvgPct"] == 4.0


def test_merge_revisions_compares_same_target_periods_only():
    older = {
        "reportDate": "2026-11-13",
        "growth": [
            {"period": "Q42026", "earningsGrowthPct": 28.0, "revenueGrowthPct": 14.0},
            {"period": "CY2026", "earningsGrowthPct": 33.0, "revenueGrowthPct": 13.5},
        ],
    }
    newer = {
        "reportDate": "2026-11-20",
        "growth": [
            {"period": "Q42026", "earningsGrowthPct": 28.9, "revenueGrowthPct": 14.3},
            {"period": "CY2027", "earningsGrowthPct": 16.4, "revenueGrowthPct": 10.0},
        ],
    }

    revisions = earnings._merge_revisions([newer, older])
    assert len(revisions) == 1
    assert revisions[0]["period"] == "Q42026"
    assert revisions[0]["fromReportDate"] == "2026-11-13"
    assert revisions[0]["toReportDate"] == "2026-11-20"
    assert revisions[0]["earningsGrowthChangePp"] == pytest.approx(0.9)
    assert revisions[0]["revenueGrowthChangePp"] == pytest.approx(0.3)


def _mock_report(day: str, source_url: str):
    return {
        "reportDate": day,
        "sourceUrl": source_url,
        "scorecard": {"reportingPct": 93, "epsBeatPct": 84, "revenueBeatPct": 74},
        "valuation": {"forward12mPe": 17.1},
        "growth": [{"period": "Q42026", "earningsGrowthPct": 28.9, "revenueGrowthPct": 14.3}],
        "revisions": [],
    }


def test_refresh_first_run_seeds_three_vintages_and_second_run_does_not_repeat(monkeypatch):
    class ReportClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 21, 12, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(earnings, "datetime", ReportClock)
    state = {}
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, content=b"pdf", request=request)

    def parsed(_content, *, source_url):
        if "111326" in source_url:
            day = "2026-11-13"
        elif "110626" in source_url:
            day = "2026-11-06"
        else:
            day = "2026-11-20"
        return _mock_report(day, source_url)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(earnings, "parse_factset_report", parsed)
    monkeypatch.setattr(earnings, "read_artifact", lambda _name: state.get("doc", {}))
    monkeypatch.setattr(
        earnings,
        "publish_artifact",
        lambda _name, doc: state.__setitem__("doc", doc),
    )
    monkeypatch.setattr(earnings, "archive", lambda *_args: "sha")
    monkeypatch.setattr(
        earnings.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    first = asyncio.run(earnings.refresh_us_earnings(force=True))
    assert first["status"] == "ready"
    assert [row["reportDate"] for row in first["reports"]] == [
        "2026-11-20",
        "2026-11-13",
        "2026-11-06",
    ]
    first_call_count = len(calls)
    second = asyncio.run(earnings.refresh_us_earnings())
    assert len(calls) == first_call_count
    assert second["reports"] == first["reports"]


def test_refresh_failure_keeps_old_reports_and_marks_stale(monkeypatch):
    old = {
        "status": "ready",
        "reports": [_mock_report("2026-11-20", "https://example.test/current.pdf")],
        "fetchedAt": "2026-11-20T00:00:00+00:00",
    }
    published = {}

    def failed(_request):
        raise httpx.ConnectError("upstream unavailable")

    real_client = httpx.AsyncClient
    monkeypatch.setattr(earnings, "read_artifact", lambda _name: old)
    monkeypatch.setattr(earnings, "publish_artifact", lambda _name, doc: published.update(doc))
    monkeypatch.setattr(
        earnings.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(failed), **kwargs),
    )

    result = asyncio.run(earnings.refresh_us_earnings(force=True))
    assert result["status"] == "stale"
    assert result["reports"] == old["reports"]
    assert published["reports"] == old["reports"]


def test_read_us_earnings_is_read_only(monkeypatch):
    sentinel = {"status": "ready", "reports": [], "revisions": []}
    monkeypatch.setattr(earnings, "read_artifact", lambda _name: sentinel)

    class UnexpectedUpstream:
        def __init__(self, **_kwargs):
            raise AssertionError("read must not construct an HTTP client")

    monkeypatch.setattr(earnings.httpx, "AsyncClient", UnexpectedUpstream)
    assert earnings.read_us_earnings()["status"] == "no_data"


def test_read_us_earnings_reads_published_projection_without_reparsing(monkeypatch):
    sentinel = {
        "status": "ready",
        "reports": [
            {"reportDate": datetime.now(UTC).date().isoformat(), "rawSha256": "a"},
        ],
    }
    monkeypatch.setattr(earnings, "read_artifact", lambda _name: sentinel)
    monkeypatch.setattr(
        earnings,
        "reproject_archived_reports",
        lambda _doc: (_ for _ in ()).throw(AssertionError("GET must not reparse")),
    )
    result = earnings.read_us_earnings()
    assert result["status"] == "ready"


def test_reproject_archived_report_requires_matching_hash_and_date(monkeypatch, tmp_path):
    content = b"archived-factset-pdf"
    digest = hashlib.sha256(content).hexdigest()
    archive_dir = tmp_path / "raw" / "equity" / "us_earnings_factset" / "2026-11-20"
    archive_dir.mkdir(parents=True)
    (archive_dir / f"{digest}.bin").write_bytes(content)
    monkeypatch.setattr(earnings, "hedge_board_data_root", lambda: tmp_path)
    monkeypatch.setattr(
        earnings,
        "parse_factset_report",
        lambda _content, *, source_url: {
            "reportDate": "2026-11-20",
            "sourceUrl": source_url,
            "sectorInsights": [{"sector": "Energy", "sectorZh": "能源"}],
        },
    )
    old = {
        "status": "ready",
        "fetchedAt": "2026-11-21T00:00:00+00:00",
        "reports": [
            {
                "reportDate": "2026-11-20",
                "sourceUrl": "factset",
                "rawSha256": digest,
                "legacy": "preserved",
            }
        ],
    }
    result = earnings.reproject_archived_reports(old)
    assert result["fetchedAt"] == old["fetchedAt"]
    assert result["reports"][0]["legacy"] == "preserved"
    assert result["reports"][0]["sectorInsights"][0]["sectorZh"] == "能源"

    (archive_dir / f"{digest}.bin").write_bytes(b"tampered")
    assert earnings.reproject_archived_reports(old)["reports"] == old["reports"]
    with pytest.raises(ValueError, match="raw_sha256_mismatch"):
        earnings.reproject_archived_reports(old, strict=True)
