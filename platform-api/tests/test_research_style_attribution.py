import numpy as np
import pytest

from app.research_style_attribution import STYLES, fit_factor_returns, standardize

pytestmark = pytest.mark.unit


def test_factor_regression_recovers_pure_styles_and_cap_neutral_industries():
    rng = np.random.default_rng(71)
    cap = np.exp(rng.uniform(18, 24, 400))
    industries = np.repeat(np.arange(4), 100)
    exposure = standardize(rng.normal(size=(len(cap), len(STYLES))), cap)
    industry_cap = np.bincount(industries, weights=cap)
    sector = np.array([-0.02, 0.01, 0.002, 0.004])
    sector -= np.average(sector, weights=industry_cap)
    expected = np.linspace(-0.001, 0.002, len(STYLES))

    returns = 0.01 + exposure @ expected + sector[industries]
    style, industry = fit_factor_returns(exposure, industries, cap, returns)

    np.testing.assert_allclose(np.average(exposure, weights=cap, axis=0), 0, atol=1e-12)
    np.testing.assert_allclose(style, expected, atol=1e-12)
    np.testing.assert_allclose(industry[:4], sector, atol=1e-12)
    assert np.average(industry[:4], weights=industry_cap) == pytest.approx(0)
    assert np.isnan(industry[4:]).all()
