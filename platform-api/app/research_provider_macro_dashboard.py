from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, field_validator

from app.research_data_schemas import ResearchApiModel
from app.research_local_data import local_json_revision, read_local_json
from app.research_option_exposure import OptionExposureSnapshot
from app.research_provider_errors import ResearchProviderError


class MacroDashboardObservation(ResearchApiModel):
    date: str
    value: Decimal | None = None


class MacroDashboardSeries(ResearchApiModel):
    series_id: str
    label: str
    status: str
    latest_value: Decimal | None = None
    unit: str
    frequency: str
    timezone: str
    source: str
    source_series_id: str | None = None
    price_lower: Decimal | None = None
    price_upper: Decimal | None = None
    source_url: str | None = None
    observation_date: str | None = None
    as_of: str | None = None
    retrieved_at: datetime | None = None
    is_stale: bool = False
    methodology_version: str
    quality_flags: list[str] = Field(default_factory=list)
    observations: list[MacroDashboardObservation] = Field(default_factory=list)

    @field_validator("retrieved_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("macro dashboard timestamps must include a timezone")
        return value


class MacroDashboardResponse(ResearchApiModel):
    schema_version: Literal["1.0"] = "1.0"
    status: str
    as_of: str
    groups: dict[str, list[MacroDashboardSeries]]
    option_distribution: dict[str, Any] = Field(default_factory=dict)
    option_exposure: dict[str, OptionExposureSnapshot] = Field(default_factory=dict)

    def select_groups(
        self, groups: str | None, series_ids: str | None = None
    ) -> MacroDashboardResponse:
        if groups is None and series_ids is None:
            return self
        selected = set(groups.split(",")) if groups is not None else set(self.groups)
        series = set(series_ids.split(",")) if series_ids is not None else None
        # Share the immutable observations with the validated provider cache; do not
        # copy or serialize unrelated histories for an individual chart request.
        return self.model_copy(update={
            "groups": {
                key: value if series is None else [row for row in value if row.series_id in series]
                for key, value in self.groups.items()
                if key in selected
            },
            "option_distribution": (
                self.option_distribution if "optionDistribution" in selected else {}
            ),
            "option_exposure": self.option_exposure if "optionExposure" in selected else {},
        })

    def apply_freshness(self, now: datetime | None = None) -> None:
        """Recheck observation age even when the producer leaves a valid old file.

        Retrieval times may deliberately stay unchanged for unchanged releases.
        Low-frequency periods therefore use their own publication tolerance.
        Unknown disclosure schedules retain producer status, never a daily SLA.
        """
        now = now or datetime.now(UTC)
        limits = {
            "daily": 7,
            "daily_business_day": 7,
            "daily_weekly_release": 14,
            "exchange_trading_day": 7,
            "weekly": 14,
            "monthly": 75,
            "quarterly": 200,
            "daily_last_collected_snapshot": 2,
        }
        for group_id, group in self.groups.items():
            if group_id == "shfeGoldCurveHistory":
                continue  # Expired contracts are historical observations, not a current feed.
            for series in group:
                if series.status in {"error", "no_data"}:
                    continue
                if group_id == "halvingCycles" and "closed_cycle" in series.quality_flags:
                    # A completed cycle has a fixed end date. Preserve its producer status.
                    continue
                if series.series_id.startswith("okx_usdt_cny_") and (
                    series.retrieved_at is None or now - series.retrieved_at > timedelta(hours=12)
                ):
                    series.is_stale = True
                    if series.status == "ready":
                        series.status = "stale"
                    if "stale_latest_observation" not in series.quality_flags:
                        series.quality_flags.append("stale_latest_observation")
                limit = limits.get(series.frequency)
                if limit is None:
                    continue
                observed = (
                    series.observation_date
                    or series.as_of
                    or (series.observations[-1].date if series.observations else None)
                )
                try:
                    day = datetime.fromisoformat((observed or "").replace("Z", "+00:00")).date()
                except ValueError:
                    series.status = "degraded"
                    if "missing_observation_date" not in series.quality_flags:
                        series.quality_flags.append("missing_observation_date")
                    continue
                if now.date() - day > timedelta(days=limit):
                    series.status = "stale"
                    series.is_stale = True
                    if "stale_latest_observation" not in series.quality_flags:
                        series.quality_flags.append("stale_latest_observation")
        for snapshot in self.option_exposure.values():
            snapshot.apply_freshness(now)
        if any(
            s.status != "ready"
            for group_id, group in self.groups.items()
            if group_id != "shfeGoldCurveHistory"
            for s in group
        ) or any(s.status != "ready" for s in self.option_exposure.values()):
            if self.status == "ready":
                self.status = "partial"

    def stale_copy(self) -> MacroDashboardResponse:
        result = self.model_copy(deep=True)
        result.status = "stale"
        for snapshot in result.option_exposure.values():
            snapshot.status = "stale"
        for series in (item for group in result.groups.values() for item in group):
            if series.status not in {"error", "no_data"}:
                series.status = "stale"
                series.is_stale = True
                if "local_artifact_unavailable" not in series.quality_flags:
                    series.quality_flags.append("local_artifact_unavailable")
        return result


class DashboardGroupReader:
    """Decode each artifact revision once; validate only requested chart groups."""
    def __init__(self, path, domain):
        from collections import OrderedDict
        self.path, self.domain = path, domain
        self.revision = None
        self.document = None
        self.views = OrderedDict()

    def load(self, groups):
        revision = local_json_revision(self.path)
        if revision is None or revision != self.revision or self.document is None:
            document = read_local_json(self.path)
            if document.get("schemaVersion") != "1.0" or not any(
                document.get("groups", {}).values()
            ):
                raise ResearchProviderError(self.domain + "_dashboard_invalid_artifact")
            self.document, self.revision = document, revision
        key = tuple(sorted(set(groups.split(","))))
        cached = self.views.get(key)
        if cached and revision is not None and cached[0] == revision:
            value = cached[1]
        else:
            document = self.document
            selected = {
                **document,
                "groups": {k: v for k, v in document["groups"].items() if k in key},
                "optionDistribution": (
                    document.get("optionDistribution", {}) if "optionDistribution" in key else {}
                ),
                "optionExposure": (
                    document.get("optionExposure", {}) if "optionExposure" in key else {}
                ),
            }
            value = MacroDashboardResponse.model_validate(selected)
            self.views[key] = (revision, value)
        self.views.move_to_end(key)
        while len(self.views) > 32:
            self.views.popitem(last=False)
        value.apply_freshness()
        return value

    def retained(self, groups):
        cached = self.views.get(tuple(sorted(set(groups.split(",")))))
        return cached[1].stale_copy() if cached else None


def _load_actual_inflation_momentum() -> list[MacroDashboardSeries]:
    result = []
    for series_id, symbol, label in (
        ("us_cpi", "CPIAUCSL", "总体 CPI 环比"),
        ("us_pce", "PCEPI", "总体 PCE 环比"),
    ):
        try:
            source = MacroDashboardSeries.model_validate(
                read_local_json(f"public/v1/macro/series/{series_id}.json")
            )
        except ResearchProviderError:
            continue
        if (
            source.source_series_id != symbol
            or source.frequency != "monthly"
            or source.unit != "index"
        ):
            continue
        observations = []
        previous_month = None
        previous_value = None
        for row in sorted(source.observations, key=lambda item: item.date):
            day = datetime.fromisoformat(row.date).date()
            month = day.year * 12 + day.month
            value = None
            if (
                previous_month == month - 1
                and previous_value is not None and previous_value > 0
                and row.value is not None and row.value > 0
            ):
                value = ((row.value / previous_value - 1) * 100).quantize(Decimal("0.0001"))
            observations.append(MacroDashboardObservation(date=row.date, value=value))
            previous_month, previous_value = month, row.value
        latest = next((row for row in reversed(observations) if row.value is not None), None)
        if latest is not None:
            result.append(source.model_copy(update={
                "series_id": f"{series_id}_mom",
                "label": label,
                "unit": "percent",
                "latest_value": latest.value,
                "observation_date": latest.date,
                "as_of": latest.date,
                "methodology_version": "seasonally-adjusted-index-mom-v1",
                "observations": observations,
            }))
    return result


class MacroDashboardProvider:
    def __init__(self, *, timeout_seconds: float, user_agent: str) -> None:
        self._timeout_seconds = timeout_seconds
        self._user_agent = user_agent
        self._last_known_good: MacroDashboardResponse | None = None
        self._revision: tuple[str, int, int, int] | None = None
        self._load_lock = asyncio.Lock()
        self._group_reader = DashboardGroupReader("public/v1/macro/dashboard.json", "macro")

    def _load(self) -> MacroDashboardResponse:
        path = "public/v1/macro/dashboard.json"
        revision = local_json_revision(path)
        if (
            revision is not None
            and revision == self._revision
            and self._last_known_good is not None
        ):
            self._last_known_good.apply_freshness()
            return self._last_known_good
        document = read_local_json(path)
        if document.get("schemaVersion") != "1.0":
            raise ResearchProviderError("macro_dashboard_schema_mismatch")
        contract = MacroDashboardResponse.model_validate(document)
        contract.apply_freshness()
        if not any(contract.groups.values()):
            raise ResearchProviderError("macro_dashboard_without_series")
        self._last_known_good = contract
        self._revision = revision
        return contract

    async def get(self, groups: str | None = None) -> MacroDashboardResponse:
        async with self._load_lock:
            try:
                # JSON decoding and Decimal validation must not block the API event loop.
                if groups is not None:
                    if "actualInflationMomentum" in groups.split(","):
                        return await asyncio.to_thread(self._load_with_inflation_momentum, groups)
                    return await asyncio.to_thread(self._group_reader.load, groups)
                return await asyncio.to_thread(self._load)
            except Exception as exc:
                if groups is not None:
                    retained = self._group_reader.retained(groups)
                    if retained is not None:
                        return retained
                if self._last_known_good is not None:
                    return self._last_known_good.select_groups(groups).stale_copy()
                if isinstance(exc, ResearchProviderError):
                    raise
                raise ResearchProviderError(
                    f"macro_dashboard_unavailable:{type(exc).__name__}"
                ) from exc

    def _load_with_inflation_momentum(self, groups: str) -> MacroDashboardResponse:
        dashboard = self._group_reader.load(groups)
        series = _load_actual_inflation_momentum()
        result = dashboard.model_copy(update={
            "groups": {**dashboard.groups, "actualInflationMomentum": series},
            "status": "partial" if len(series) < 2 else dashboard.status,
        })
        result.apply_freshness()
        return result
