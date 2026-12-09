"""Business question 2, part d: a multivariable linear model of town filing rates on affordability and housing measures.

The pairwise correlations (q2b) show each measure on its own. This model asks how much of the difference between
towns the measures explain *together*, and which towns file far more (or less) than their affordability predicts.

- Target: eviction filings per 1,000 renter households (2024-25 average), one row per town (sql/analysis/q2d_model_data.sql).
- Predictors are standardised, so each coefficient is the change in the filing rate for a one-standard-deviation
  difference in that measure, holding the others constant.
- Fit: ordinary least squares (numpy). Honest accuracy: 5-fold cross-validated R-squared, folds assigned by town name
  order (deterministic), compared with a model using renter income alone.
- Descriptive, not causal: the coefficients describe associations across towns.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TARGET = "filing_rate_per_1000_renters"
MEASURES = {
    "median_renter_income": "Median renter household income",
    "poverty_rate_pct": "Poverty rate",
    "rent_burden_30plus_pct": "Renters paying 30%+ of income on rent",
    "rental_vacancy_rate_pct": "Rental vacancy rate",
    "renter_share_pct": "Renter share of households",
    "renter_units_built_1980_later_pct": "Renter homes built 1980 or later",
}
HOUSING_AGE = "renter_units_built_1980_later_pct"   # the one housing-stock measure (ETL rule R12)
FOLDS = 5


def fit(df: pd.DataFrame, cols: list[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Least-squares fit on standardised predictors; returns (intercept + coefficients, means, standard deviations)."""
    x = df[cols].to_numpy(float)
    mu, sd = x.mean(axis=0), x.std(axis=0)
    a = np.column_stack([np.ones(len(x)), (x - mu) / sd])
    beta, *_ = np.linalg.lstsq(a, df[TARGET].to_numpy(float), rcond=None)
    return beta, mu, sd


def predict(model: tuple[np.ndarray, np.ndarray, np.ndarray], df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    beta, mu, sd = model
    return np.column_stack([np.ones(len(df)), (df[cols].to_numpy(float) - mu) / sd]) @ beta


def r_squared(y: np.ndarray, pred: np.ndarray) -> float:
    return float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def cross_validated_r2(df: pd.DataFrame, cols: list[str], folds: int = FOLDS) -> float:
    """Each town is predicted by a model fitted without it (fold = position in town-name order mod `folds`)."""
    df = df.sort_values("town_name").reset_index(drop=True)
    fold = np.arange(len(df)) % folds
    pred = np.empty(len(df))
    for f in range(folds):
        model = fit(df[fold != f], cols)
        pred[fold == f] = predict(model, df[fold == f], cols)
    return r_squared(df[TARGET].to_numpy(float), pred)


def run(df: pd.DataFrame) -> dict:
    """Fit the full model; return coefficient and town tables plus summary statistics."""
    cols = list(MEASURES)
    df = df.dropna(subset=cols + [TARGET]).sort_values("town_name").reset_index(drop=True)
    model = fit(df, cols)
    y = df[TARGET].to_numpy(float)
    pred = predict(model, df, cols)
    beta, mu, sd = model
    coefficients = pd.DataFrame({
        "measure": [MEASURES[c] for c in cols],
        "town_average": mu.round(1),
        "one_sd": sd.round(1),
        "change_in_rate_per_sd": beta[1:].round(1),
    }).sort_values("change_in_rate_per_sd", key=abs, ascending=False).reset_index(drop=True)
    towns = df[["town_name", "county_name", "renter_households", TARGET]].copy()
    towns["predicted_rate"] = pred.round(1)
    towns["difference"] = (y - pred).round(1)
    towns = towns.sort_values(["difference", "town_name"], ascending=[False, True]).reset_index(drop=True)
    return {
        "coefficients": coefficients,
        "towns": towns,
        "towns_used": int(len(df)),
        "average_rate": round(float(beta[0]), 1),
        "r2": round(r_squared(y, pred), 3),
        "cv_r2": round(cross_validated_r2(df, cols), 3),
        "cv_r2_income_only": round(cross_validated_r2(df, ["median_renter_income"]), 3),
        "cv_r2_without_housing_age": round(cross_validated_r2(df, [c for c in cols if c != HOUSING_AGE]), 3),
    }
