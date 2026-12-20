"""Read Barker's public Chinese campaign cards once per daily research cycle."""

import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from bs4 import BeautifulSoup, Tag

from app.research_local_data import read_local_json, write_local_json
from app.research_provider_errors import ResearchProviderError

URL = "https://app.barker.money/campaigns"
PATH = "public/v1/crypto/barker-campaigns.json"


def _campaign_details(page: BeautifulSoup) -> dict[str, dict]:
    # Only use the embedded public list for asset names, exact dates and restrictions.
    # A campaign's raw APY can differ from the value displayed on its card.
    decoder = json.JSONDecoder(parse_float=Decimal)
    parts = []
    for script in page.find_all("script"):
        text = str(script.string or "")
        for match in re.finditer(r"self\.__next_f\.push\(\[1,", text):
            value, _ = decoder.raw_decode(text, match.end())
            if isinstance(value, str):
                parts.append(value)
    content = "".join(parts)
    start = re.search(r'"initialCampaigns"\s*:\s*(?=\[)', content)
    if not start:
        raise ValueError("Barker campaign details missing")
    rows, _ = decoder.raw_decode(content, start.end())
    return {str(row["id"]): row for row in rows if isinstance(row, dict)}


def _card(card: Tag, details: dict[str, dict]) -> dict[str, Any]:
    link = card.select_one('a[href^="/campaigns/"]')
    campaign = re.fullmatch(
        r"/campaigns/(\d+)(?:#comments)?", str(link.get("href") if link else "")
    )
    desktop = card.find_all("div", recursive=False)[-1]
    cells = desktop.find_all("div", recursive=False)
    title = list(cells[0].stripped_strings)
    quote = cells[1].select_one(".campaign-apy-value")
    rate = quote.get_text(strip=True) if quote else ""
    rate_info = cells[1].select_one("button[aria-label]")
    example = next((value for value in cells[1].stripped_strings if "本金" in value), None)
    if not campaign or "→" not in title or not re.fullmatch(r"-?\d+(?:\.\d+)?%", rate):
        raise ValueError("Invalid Barker card")
    number = campaign[1]
    detail = details[number]
    split = title.index("→")
    if split < 3 or not title[split + 1 :] or detail.get("asset_class") != "stablecoin":
        raise ValueError("Unexpected Barker campaign")
    end = detail["end_date"]
    if end is not None and datetime.fromisoformat(end).tzinfo is None:
        raise ValueError("Missing campaign time zone")
    tags = list(cells[2].stripped_strings)
    if not tags:
        raise ValueError("Missing Barker conditions")
    return {
        "id": number,
        "name": title[0],
        "platform": title[split - 2],
        "entry": title[split - 1],
        "product": " ".join(title[split + 1 :]),
        "asset": detail["asset_symbol"],
        "apyPct": str(Decimal(rate[:-1])),
        "apyNote": rate_info.get("aria-label") if rate_info else None,
        "example": example,
        "tags": tags,
        "notes": detail.get("notes"),
        "expiresAt": end,
        "lockDays": detail.get("lock_days"),
        "redemptionDays": detail.get("redemption_days"),
    }


def parse_campaigns(html: str) -> list[dict[str, Any]]:
    page = BeautifulSoup(html, "html.parser")
    count = re.search(r"(\d+)\s*个进行中的稳定币收益活动", page.get_text(" ", strip=True))
    if not count:
        raise ValueError("Barker campaign total missing")
    details = _campaign_details(page)
    cards = [_card(card, details) for card in page.select(".interactive-card")]
    if len(cards) != int(count[1]) or len({card["id"] for card in cards}) != len(cards):
        raise ValueError("Barker campaign count mismatch")
    return cards


def read_campaigns() -> dict[str, Any]:
    try:
        snapshot = read_local_json(PATH)
    except ResearchProviderError:
        return {"source": URL, "status": "no_data", "campaigns": [], "retrievedAt": None}
    if not isinstance(snapshot.get("campaigns"), list) or snapshot.get("source") != URL:
        raise ResearchProviderError("invalid_barker_snapshot")
    if (
        snapshot.get("retrievedAt")
        and _time(snapshot["retrievedAt"]).date() < datetime.now(UTC).date()
    ):
        snapshot["status"] = "stale"
    return snapshot


def _time(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ResearchProviderError("invalid_barker_timestamp")
    return stamp.astimezone(UTC)


def refresh_campaigns() -> str:
    now = datetime.now(UTC)
    previous = read_campaigns()
    # Midnight UTC is 08:00 Beijing. A service restart must not repeat today's read.
    if previous.get("retrievedAt") and _time(previous["retrievedAt"]).date() >= now.date():
        return "up_to_date"
    if previous.get("attemptedAt") and now - _time(previous["attemptedAt"]) < timedelta(hours=1):
        return previous["status"]
    snapshot = {**previous, "attemptedAt": now.isoformat()}
    try:
        response = httpx.get(
            URL, headers={"Accept-Language": "zh-CN,zh;q=0.9"}, timeout=20, trust_env=True
        )
        response.raise_for_status()
        campaigns = parse_campaigns(response.text)
    except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError):
        snapshot["status"] = "stale" if previous.get("retrievedAt") else "error"
    else:
        snapshot.update(
            status="ready", retrievedAt=datetime.now(UTC).isoformat(), campaigns=campaigns
        )
    write_local_json(PATH, snapshot)
    return snapshot["status"]
