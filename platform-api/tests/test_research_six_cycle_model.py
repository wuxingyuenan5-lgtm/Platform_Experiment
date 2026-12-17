import numpy as np
import pandas as pd
import pytest

from app.research_six_cycle_model import (
    ASSET_WEIGHTS,
    fiscal_transition,
    implied_cycle_probabilities,
    policy_vote,
    portfolio_replay,
    pulse,
    release_on_days,
    stages,
    target_risk_budget,
    var_forecast,
)

pytestmark = pytest.mark.unit


def test_six_directions_with_gap_and_unmapped_carry():
    values = [
        (1, -1, 1),
        (1, 1, -1),
        (1, 1, 1),
        (-1, 1, -1),
        (-1, 1, 1),
        (-1, -1, 1),
        (-1, -1, -1),
        (1, -1, -1),
        (1, np.nan, -1),
        (1, -1, 1),
    ]
    result = stages(pd.DataFrame(values))
    assert result.fillna(0).tolist() == [0, 1, 2, 2, 3, 4, 5, 6, 0, 6]


def test_credit_uses_year_over_year_rolling_flow_and_conservative_publication():
    months = pd.date_range("2020-01-01", periods=28, freq="MS")
    flows = pd.Series(np.r_[np.ones(12), np.full(12, 2), np.full(4, 3)], index=months)
    changes = pulse(flows.cumsum(), loans_balance=True)
    assert changes.iloc[:24].isna().all()
    assert changes.iloc[24] == pytest.approx((25 / 13 - 1) * 100)
    exposed = release_on_days(changes, pd.DatetimeIndex(["2022-02-19", "2022-02-20"]))
    assert np.isnan(exposed.iloc[0])
    assert exposed.iloc[1] == changes.iloc[24]


def test_policy_event_waits_for_coverage_and_expires_after_90_calendar_days():
    days = pd.date_range("2024-01-01", "2024-10-01", freq="D")
    policy = pd.Series(
        [2, 1.5, 1.5], index=pd.to_datetime(["2024-01-01", "2024-04-15", "2024-09-01"])
    )
    result = policy_vote(policy, days, event_series=True)
    assert np.isnan(result["2024-02-01"])
    assert result["2024-04-14"] == 0
    assert result["2024-04-15"] == result["2024-07-13"] == 1
    assert result["2024-07-14"] == 0


def test_replay_applies_only_prior_stage_and_does_not_fake_missing_signal():
    days = pd.date_range("2024-01-02", periods=6)
    prices = pd.DataFrame(
        {"stock": [100, 100, 110, 110, 90, 90], "bond": [100] * 6, "gold": [100] * 6},
        index=days,
    )
    phase = pd.Series([6, 2, 2, np.nan, 6, 6], index=days)
    nav, positions = portfolio_replay(prices, phase, ASSET_WEIGHTS)
    assert nav.dropna().tolist() == pytest.approx([1, 1.1, 1.1, 1.1])
    assert np.isnan(nav[days[4]])
    assert positions.loc[days[2], "stock"] == 1
    assert positions.loc[days[5], "bond"] == 0.5


def test_risk_budget_matches_risk_contributions_and_uses_cash_for_target_volatility():
    covariance = np.diag([0.04, 0.01, 0.0225])
    budget = np.array([2.0, 1.0, 1.0])
    weights = target_risk_budget(covariance, budget, 0.03)
    assert 0 < weights.sum() < 1
    assert np.sqrt(weights @ covariance @ weights) == pytest.approx(0.03)
    contribution = weights * (covariance @ weights)
    assert contribution / contribution.sum() == pytest.approx([0.5, 0.25, 0.25])


def test_var_is_recursive_and_rejects_an_incomplete_end_of_sample():
    rng = np.random.default_rng(23)
    matrix = np.array([[0.45, 0.10], [0.15, 0.50]])
    data = np.zeros((160, 2))
    for i in range(1, len(data)):
        data[i] = matrix @ data[i - 1] + rng.normal(0, 0.01, 2)
    frame = pd.DataFrame(data, index=pd.period_range("2000-01", periods=len(data), freq="M"))
    out = var_forecast(frame, lag=1, horizon=4)
    assert out.index[0] == frame.index[-1] + 1
    assert len(out) == 4
    assert np.linalg.norm(out.iloc[-1]) < np.linalg.norm(frame.iloc[-1])
    frame.iloc[-1] = np.nan
    with pytest.raises(ValueError, match="样本"):
        var_forecast(frame, lag=1, horizon=4)


def test_asset_implied_softmax_learns_six_classes_and_preserves_coverage():
    features = pd.DataFrame(np.repeat(np.eye(6), 10, axis=0))
    phase = pd.Series(np.repeat(np.arange(1, 7), 10), index=features.index)
    predictions = implied_cycle_probabilities(features, phase, pd.Series(np.eye(6)[2]))
    assert predictions.sum() == pytest.approx(1)
    assert predictions.argmax() == 2
    assert predictions[2] > 0.8
    with pytest.raises(ValueError, match="六阶段"):
        implied_cycle_probabilities(features.iloc[:-10], phase, pd.Series(np.eye(6)[2]))


def test_fiscal_overlay_remains_separate_from_the_six_base_stages():
    result = fiscal_transition(
        pd.Series([6.0, 6.0, 2.0, 6.0]), pd.Series([2.1, 1.9, 3.0, np.nan]), 2.0
    )
    assert result.iloc[:3].tolist() == [7.0, 6.0, 2.0]
    assert np.isnan(result.iloc[3])
