"""Tests for the multivariable affordability model (business question 2, part d)."""
import importlib.util

import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="module")
def model(root):
    spec = importlib.util.spec_from_file_location("affordability_model", root / "analysis" / "affordability_model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_model_recovers_a_known_relationship(model):
    rng = np.random.default_rng(0)
    n = 200
    df = pd.DataFrame({c: rng.normal(10, 2, n) for c in model.MEASURES})
    df["town_name"] = [f"Town {i:03d}" for i in range(n)]
    df["county_name"], df["renter_households"] = "Test", 1000
    z = (df["poverty_rate_pct"] - df["poverty_rate_pct"].mean()) / df["poverty_rate_pct"].std(ddof=0)
    df[model.TARGET] = 30 + 3 * z                       # the rate depends on poverty only
    out = model.run(df)
    coef = dict(zip(out["coefficients"]["measure"], out["coefficients"]["change_in_rate_per_sd"]))
    assert coef["Poverty rate"] == 3.0
    assert all(abs(v) < 0.05 for k, v in coef.items() if k != "Poverty rate")
    assert out["average_rate"] == 30.0 and out["r2"] == 1.0 and out["cv_r2"] > 0.999


def test_model_on_the_warehouse(model, con, root):
    df = con.execute((root / "sql" / "analysis" / "q2d_model_data.sql").read_text(encoding="utf-8")).df()
    out = model.run(df)
    assert out["towns_used"] == len(df) >= 200
    assert 0 < out["cv_r2_income_only"] < out["cv_r2"] < out["r2"] < 0.5   # affordability explains only part
    towns = out["towns"]
    assert abs(towns["difference"].mean()) < 0.1                           # least-squares residuals average zero
    assert towns.iloc[0]["town_name"] == "Randolph"                        # the largest gap above prediction
    assert list(towns["difference"]) == sorted(towns["difference"], reverse=True)
