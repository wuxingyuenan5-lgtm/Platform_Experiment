"""Independent public feeds for the research views. GET never contacts an upstream."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import ssl
from datetime import UTC, datetime, timedelta
from threading import Lock
from zoneinfo import ZoneInfo

import httpx
import truststore

from app import research_china_breakdown as breakdown
from app import research_macro_supplement as macro
from app import research_us_breakdown as us
from app.data_audit_calendar import cached_sessions
from app.research_index_composition import (
    CNI,
    CSI,
    INDICES,
    composition,
    composition_view,
    parse_weights,
)
from app.research_local_data import (
    hedge_board_data_root,
    local_json_revision,
    read_local_json,
    write_local_json,
)
from app.research_provider_errors import ResearchProviderError

ROOT = "public/v1/research-native"
EM = "https://datacenter-web.eastmoney.com/api/data/v1/get"
LOG = logging.getLogger(__name__)
_LOCK = Lock()


def _item(key):
    path = f"{ROOT}/{key}.json"
    return read_local_json(path) if local_json_revision(path) else {}


def _store(key, data):
    write_local_json(f"{ROOT}/{key}.json", data)


def _fetch(client, url, params=None):
    if not url.startswith(
        (
            macro.NBS,
            breakdown.JD,
            us.BLS,
            us.PR,
            us.REPORTS,
            "https://www.bls.gov/bls/news-release/",
            "https://www.pbc.gov.cn/",
            CSI,
            CNI,
            EM,
        )
    ):
        raise ValueError("unexpected source")
    r = client.get(url, params=params)
    r.raise_for_status()
    return r.content


def _archive(key, content):
    digest = hashlib.sha256(content).hexdigest()
    path = hedge_board_data_root() / "raw/research/native" / key / digest
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return digest


def _publish_rows(key, rows, source):
    if not rows:
        raise ValueError("no observations")
    old = _item(key)
    if old.get("date", "") > rows[-1]["date"]:
        raise ValueError("observation date regressed")
    _store(
        key,
        {
            "source": source,
            "date": rows[-1]["date"],
            "data": {"rows": rows},
            "updatedAt": datetime.now(UTC).isoformat(),
        },
    )


def _update_deposits(client):
    existing = _item("deposits").get("data", {}).get("rows", [])
    records = {
        r["date"]: {k: v for k, v in r.items() if not k.endswith("Change")} for r in existing
    }
    links = macro.bank_years(_fetch(client, macro.PBC))
    newest = ""
    for page in links[: 2 if len(records) >= 30 else 4]:
        url = macro.bank_file(_fetch(client, page))
        raw = _fetch(client, url)
        rows = macro.parse_bank(raw)
        newest = max(newest, max(r["date"] for r in rows))
        digest = _archive("deposits", raw)
        for r in rows:
            records[r["date"]] = {**r, "url": url, "digest": digest}
    if newest < max(records, default=""):
        raise ValueError("regressed deposit releases")
    _publish_rows("deposits", macro.month_rows(records), macro.PBC)


def _update_housing(client):
    names = ("homes", "property")
    periods = {k: {r["date"]: r for r in _item(k).get("data", {}).get("rows", [])} for k in names}
    links = {}
    required = (
        3
        if all(len(r) >= 10 for r in periods.values()) and not _item("state/housing").get("failed")
        else 14
    )
    for i in range(24):
        links.update(macro.nbs_links(_fetch(client, macro.NBS + (f"index_{i}.html" if i else ""))))
        if all(sum(1 for k, _ in links if k == kind) >= required for kind in names):
            break
    failures = []
    for kind in names:
        matches = sorted(
            [(month, url) for (key, month), url in links.items() if key == kind], reverse=True
        )
        if not matches or matches[0][0] < max(periods[kind], default=""):
            failures.append(kind)
            continue
        rows = periods[kind]
        for month, url in matches:
            if month in rows and rows[month].get("url") == url and month != matches[0][0]:
                continue
            try:
                raw = _fetch(client, url)
                values = (macro.parse_homes if kind == "homes" else macro.parse_property)(raw)
                rows[month] = {"date": month, "url": url, "digest": _archive(kind, raw), **values}
            except (httpx.HTTPError, ValueError, KeyError, ArithmeticError, IndexError):
                LOG.warning("NBS monthly table unavailable %s %s", kind, month)
                failures.append(month)
        if rows:
            _publish_rows(kind, [rows[d] for d in sorted(rows)], macro.NBS)
    if failures:
        raise ValueError("unavailable housing releases: " + ",".join(failures))


def _update_composition(client):
    previous = {r["code"]: r for r in _item("composition").get("series", [])}
    stamp = datetime.now(UTC)
    month = (stamp + timedelta(hours=8)).strftime("%Y-%m")
    failed = []
    for code in INDICES:
        old = previous.get(code, {})
        if (
            old.get("checkedAt")
            and stamp - datetime.fromisoformat(old["checkedAt"]) < timedelta(hours=20)
            and not old.get("stale")
        ):
            continue
        try:
            if code.startswith("399"):
                raw = _fetch(
                    client, CNI, {"indexcode": code, "dateStr": month, "pageNum": 1, "rows": 500}
                )
            else:
                raw = _fetch(client, CSI + code + "closeweight.xls")
            latest = parse_weights(code, raw)
            latest["digest"] = _archive("composition/" + code, raw)
            item = composition(code, latest, old)
            previous[code] = {**item, "checkedAt": stamp.isoformat()}
        except Exception:
            LOG.exception("Index weight update failed for %s", code)
            failed.append(code)
            if old:
                old["stale"] = True
    if previous:
        _store(
            "composition",
            {
                "series": [previous[k] for k in INDICES if k in previous],
                "updatedAt": stamp.isoformat(),
                "failed": failed,
            },
        )
    if failed:
        raise ValueError("unavailable weight files: " + ",".join(failed))


def _em_table(client, report, day):
    params = {
        "reportName": report,
        "columns": "ALL",
        "source": "WEB",
        "client": "WEB",
        "pageSize": "500",
        "pageNumber": "1",
        "filter": f"(TRADE_DATE='{day}')",
    }
    rows = []
    for number in range(1, 21):
        params["pageNumber"] = str(number)
        payload = json.loads(_fetch(client, EM, params))
        result = payload.get("result")
        if not result:
            if report == "RPT_ORGANIZATION_TRADE_DETAILS" and payload.get("code") == 9201:
                return []
            raise ValueError("billboard not published")
        rows.extend(result["data"])
        if number >= int(result["pages"]):
            break
    if len(rows) != int(result["count"]) or any(row["TRADE_DATE"][:10] != day for row in rows):
        raise ValueError("partial or mixed date billboard")
    return rows


def _billboard(client, day):
    stocks = _em_table(client, "RPT_DAILYBILLBOARD_DETAILSNEW", day)
    if not stocks:
        raise ValueError("empty billboard")
    org = _em_table(client, "RPT_ORGANIZATION_TRADE_DETAILS", day)
    buy = _em_table(client, "RPT_BILLBOARD_DAILYDETAILSBUY", day)
    sell = _em_table(client, "RPT_BILLBOARD_DAILYDETAILSSELL", day)
    names = {r["SECURITY_CODE"]: r["SECURITY_NAME_ABBR"] for r in stocks}

    def name(r):
        return {
            "name": r.get("SECURITY_NAME_ABBR") or names[r["SECURITY_CODE"]],
            "code": r["SECURITY_CODE"],
            "reason": r["EXPLANATION"],
            "chg": r["CHANGE_RATE"],
        }

    def seats(records):
        return [
            {
                **name(r),
                "dept": r["OPERATEDEPT_NAME"],
                "buy": r["BUY"],
                "sell": r["SELL"],
                "net": r["NET"],
            }
            for r in records
            if r.get("OPERATEDEPT_NAME")
        ]

    data = {
        "stocks": [
            {
                **name(r),
                "turnover": r["TURNOVERRATE"],
                "amount": r["ACCUM_AMOUNT"],
                "buy": r["BILLBOARD_BUY_AMT"],
                "sell": r["BILLBOARD_SELL_AMT"],
                "net": r["BILLBOARD_NET_AMT"],
            }
            for r in stocks
        ],
        "org": [
            {
                **name(r),
                "buy": r["BUY_AMT"],
                "sell": r["SELL_AMT"],
                "net": r["NET_BUY_AMT"],
                "buyTimes": r["BUY_TIMES"],
                "sellTimes": r["SELL_TIMES"],
            }
            for r in org
        ],
        "buySeats": seats(buy),
        "sellSeats": seats(sell),
    }
    for key, records in data.items():
        records.sort(
            key=lambda r: r[{"buySeats": "buy", "sellSeats": "sell"}.get(key, "net")] or 0,
            reverse=True,
        )
    if not data["buySeats"] or not data["sellSeats"]:
        raise ValueError("missing trade seats")
    digest = _archive(
        "lhb/" + day, json.dumps([stocks, org, buy, sell], ensure_ascii=False).encode()
    )
    _store(
        "lhb/" + day,
        {
            "date": day,
            "updatedAt": datetime.now(UTC).isoformat(),
            "source": EM,
            "digest": digest,
            "data": data,
        },
    )


def closed_lhb_dates(now=None):
    local = (now or datetime.now(UTC)).astimezone(ZoneInfo("Asia/Shanghai"))
    end = local.date()
    if (local.hour, local.minute) < (15, 35):
        end -= timedelta(days=1)
    return sorted(
        (d for d in cached_sessions(end.isoformat()) if d <= end.isoformat()), reverse=True
    )


def archived_lhb_dates():
    folder = hedge_board_data_root() / ROOT / "lhb"
    dates = []
    for path in folder.glob("????-??-??.json"):
        try:
            day = datetime.strptime(path.stem, "%Y-%m-%d").date().isoformat()
        except ValueError:
            continue
        if day == path.stem and local_json_revision(f"{ROOT}/lhb/{day}.json"):
            dates.append(day)
    return sorted(dates, reverse=True)


def _update_lhb(client):
    days = closed_lhb_dates()[:14]
    if not days:
        raise ValueError("waiting for a closing session")
    failed = []
    for day in days:
        if day != days[0] and local_json_revision(f"{ROOT}/lhb/{day}.json"):
            continue
        try:
            _billboard(client, day)
        except (ValueError, httpx.HTTPError, KeyError, TypeError, ArithmeticError):
            LOG.warning("Billboard incomplete: %s", day, exc_info=True)
            failed.append(day)
    if failed:
        raise ValueError("incomplete sessions: " + ",".join(failed))


def _update_breakdowns(client):
    cached = {
        k: {r["date"]: r for r in _item(k).get("data", {}).get("rows", [])} for k in breakdown.KEYS
    }
    bootstrap = min(map(len, cached.values())) < 35
    publications = {}
    analyses = {}
    errors = []
    for base, links, comment, count in [
        (macro.NBS, publications, False, 50 if bootstrap else 4),
        (breakdown.JD, analyses, True, 22 if bootstrap else 3),
    ]:
        for i in range(count):
            path = f"index_{i}.html" if i else "index.html" if comment else ""
            try:
                links.update(breakdown.links(_fetch(client, base + path), comment))
            except httpx.HTTPError:
                errors.append(base + path)
    for kind, rows in cached.items():
        dates = sorted([d for k, d in publications if k == kind], reverse=True)
        if not dates or dates[0] < max(rows, default=""):
            errors.append(kind)
            continue
        for day in dates:
            url = publications[kind, day]
            commentary = analyses.get((kind, day))
            old = rows.get(day, {})
            if (
                day != dates[0]
                and old.get("url") == url
                and (not commentary or old.get("analysis") == commentary)
            ):
                continue
            try:
                raw = _fetch(client, url)
                groups = breakdown.parse(kind, day, raw)
                row = {"date": day, "url": url, "groups": groups, "digest": _archive(kind, raw)}
                if commentary:
                    extra = _fetch(client, commentary)
                    if not macro._doc(extra).title:
                        raise ValueError("analysis unavailable")
                    breakdown.interpret(groups, kind, extra)
                    row.update(analysis=commentary, analysisDigest=_archive(kind, extra))
                elif old.get("analysis"):
                    raise ValueError("missing analysis")
                rows[day] = row
            except (
                httpx.HTTPError,
                ValueError,
                IndexError,
                KeyError,
                StopIteration,
                ArithmeticError,
            ):
                LOG.warning("Invalid economic release %s %s", kind, day, exc_info=True)
                errors.append(day)
        if rows:
            _publish_rows(kind, [rows[d] for d in sorted(rows)], macro.NBS)
    if errors:
        raise ValueError("unavailable releases: " + ",".join(errors))


def _update_us_prices(client, key):
    kind = key[3:]
    url = us.BLS + kind + ".t01.htm"
    old = _item(key)
    rows = {r["date"]: r for r in old.get("data", {}).get("rows", [])}
    current = _fetch(client, url)
    latest = us.prices(key, current)
    if latest["date"] < old.get("date", ""):
        raise ValueError("regressed BLS release")
    index = "https://www.bls.gov/bls/news-release/" + kind + ".htm"
    archive = us.price_links(kind, _fetch(client, index))
    found = {r["url"] for r in rows.values()}
    for link in archive:
        if link in found:
            continue
        raw = _fetch(client, link)
        row = us.prices(key, raw)
        if row["date"] <= latest["date"]:
            rows[row["date"]] = {**row, "url": link, "digest": _archive(key, raw)}
    if rows.get(latest["date"], {}).get("url", url) == url:
        rows[latest["date"]] = {**latest, "url": url, "digest": _archive(key, current)}
    _publish_rows(key, [rows[d] for d in sorted(rows)], index)


def _update_us_pmi(client):
    key = "us-pmi"
    rows = {r["date"]: r for r in _item(key).get("data", {}).get("rows", [])}
    reports = {}
    for page in range(1, 7):
        url = us.PR + (f"?page={page}&pagesize=25" if page > 1 else "")
        reports.update(us.ism_links(_fetch(client, url)))
        if rows and reports and min(d for d, _ in reports) < max(rows):
            break
    if not reports or max(d for d, _ in reports) < max(rows, default=""):
        raise ValueError("missing ISM releases")
    for (day, sector), url in sorted(reports.items()):
        label = "制造业分项" if sector == "manufacturing" else "服务业分项"
        row = rows.setdefault(day, {"date": day, "groups": {}, "links": {}, "digests": {}})
        if row["links"].get(label) == url:
            continue
        raw = _fetch(client, url)
        row["groups"][label] = us.ism(raw, day, sector)
        row["links"][label] = url
        row["digests"][label] = _archive(key, raw)
        row["url"] = row["links"].get("制造业分项", url)
    _publish_rows(key, [rows[d] for d in sorted(rows)], us.PR)


JOBS = {
    "us-cpi": lambda client: _update_us_prices(client, "us-cpi"),
    "us-ppi": lambda client: _update_us_prices(client, "us-ppi"),
    "us-pmi": _update_us_pmi,
    "breakdowns": _update_breakdowns,
    "deposits": _update_deposits,
    "housing": _update_housing,
    "composition": _update_composition,
    "lhb": _update_lhb,
}


def read_topic(topic: str, day: str | None = None):
    if topic == "bond-spread":
        rows = macro.bond_spread()
        return {"date": rows[-1]["date"], "source": "中美国债收益率", "data": {"rows": rows}}
    if topic in (*breakdown.KEYS, "us-cpi", "us-ppi", "us-pmi"):
        result = _item(topic)
        if not result:
            raise ResearchProviderError("research_topic_unavailable")
        return {
            **result,
            "stale": bool(
                _item("state/" + (topic if topic.startswith("us-") else "breakdowns")).get("failed")
            ),
        }
    if topic == "housing-credit":
        return macro.housing_credit()
    if topic not in {"lhb", "deposits", "homes", "property", "composition"}:
        raise ValueError("unknown research topic")
    key = "housing" if topic in ("homes", "property") else topic
    state = _item("state/" + key)
    if topic == "lhb":
        dates = archived_lhb_dates()
        selected = day or (dates[0] if dates else "")
        result = (
            _item("lhb/" + selected)
            if selected in dates
            else {"date": selected, "data": None, "source": EM}
        )
        return {
            **result,
            "dates": dates,
            "stale": bool(state.get("failed"))
            and (selected not in dates or state.get("session") == selected),
        }
    result = _item(topic)
    if not result:
        raise ResearchProviderError("research_topic_unavailable")
    if topic == "composition":
        indices = composition_view(result["series"])
        result = {
            "date": max(r["current"]["date"] for r in indices),
            "source": "中证指数 / 国证指数",
            "updatedAt": result["updatedAt"],
            "data": {"indices": indices, "failed": result.get("failed", [])},
        }
    return {**result, "stale": bool(state.get("failed"))}


def refresh_due(*, force=False, only=None):
    if not _LOCK.acquire(blocking=False):
        return
    try:
        with httpx.Client(
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
            timeout=15,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        ) as client:
            for key, job in JOBS.items():
                if only and key not in only:
                    continue
                state = _item("state/" + key)
                now = datetime.now(UTC)
                days = closed_lhb_dates() if key == "lhb" else []
                day = days[0] if days else ""
                if (
                    not force
                    and state.get("session", "") == day
                    and state.get("retryAt", "") > now.isoformat()
                ):
                    continue
                try:
                    job(client)
                    state = {"successAt": now.isoformat(), "failed": False}
                except Exception:
                    LOG.exception("Research update failed: %s", key)
                    state["failed"] = True
                interval = 1 if state["failed"] else 6 if key == "lhb" else 24
                state.update(
                    attemptedAt=now.isoformat(),
                    session=day,
                    retryAt=(now + timedelta(hours=interval)).isoformat(),
                )
                _store("state/" + key, state)
    finally:
        _LOCK.release()


async def run_periodic():
    while True:
        try:
            await asyncio.to_thread(refresh_due)
        except Exception:
            LOG.exception("Research topic scheduler failed")
        await asyncio.sleep(1800)
