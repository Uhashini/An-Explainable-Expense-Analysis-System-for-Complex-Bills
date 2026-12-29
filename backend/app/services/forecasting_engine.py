"""
Pantrix ML Forecasting & Prescriptive Optimization Engine
=========================================================

Provides lightweight, interpretable, production-grade statistical and ML models
specifically designed for sparse consumer receipt data:

1. Hierarchical Spending Forecaster (SM-FORECAST):
   - Separates high-frequency Perishables (linearly burn-rate scaled) from lumpy
     Bulk Staples (restock-bounded, avoiding early-month Day-2 explosion).
   - Fits Damped Holt's Exponential Smoothing (`statsmodels`) on historical months
     to form an informative prior.
   - Applies Empirical Bayesian Shrinkage blending current-month pace with the
     historical prior weighted by month progress (w = days_elapsed / days_in_month).
   - Computes a distribution-free 80% Conformal/MAD Prediction Interval.

2. Time-Decayed Nutrition Trajectory Forecaster (EH-FORECAST):
   - Computes personalized RDA targets using Mifflin-St Jeor BMR/TDEE & body-weight
     protein multipliers from UserOnboarding, normalized by household_size.
   - Fits exponentially time-decayed Weighted Ridge Regression (`sklearn.linear_model.Ridge`)
     across weekly nutrient baskets to project next-week intake & dietary drift.

3. Prescriptive Diet-Budget Basket Optimizer:
   - Formulates nutrient-gap closure as a Constrained Linear Program solved via
     HiGHS (`scipy.optimize.linprog`), respecting vegetarian/vegan/allergen filters
     to recommend minimum-cost grocery additions.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    HOLT_AVAILABLE = True
except ImportError:
    HOLT_AVAILABLE = False

try:
    from sklearn.linear_model import Ridge
    RIDGE_AVAILABLE = True
except ImportError:
    RIDGE_AVAILABLE = False

try:
    from scipy.optimize import linprog
    LINPROG_AVAILABLE = True
except ImportError:
    LINPROG_AVAILABLE = False


# Perishable categories are replenished frequently throughout the month;
# Staple categories are typically bought in bulk once or twice per month.
PERISHABLE_CATEGORIES = {
    "Fruits", "Vegetables", "Dairy", "Eggs", "Meat",
    "Seafood", "Bakery", "Beverages", "Snacks",
}
STAPLE_CATEGORIES = {
    "Grains", "Pulses", "Oils", "Spices", "Frozen",
    "Personal Care", "Household", "Other",
}

# Candidate Indian grocery items (per 100g edible unit) with typical retail price (₹ / 100g)
# Used by the Linear Programming optimizer when closing dietary nutrient gaps at minimal cost.
PRESCRIPTIVE_FOOD_CATALOG: List[Dict[str, Any]] = [
    {"name": "Moong Dal",      "unit": "100g", "price": 14.0, "cal": 347, "prot": 24.0, "fib": 16.3, "sug": 1.8, "veg": True,  "vegan": True,  "allergens": []},
    {"name": "Chana Dal",      "unit": "100g", "price": 11.0, "cal": 360, "prot": 20.8, "fib": 15.0, "sug": 2.0, "veg": True,  "vegan": True,  "allergens": []},
    {"name": "Soya Chunks",    "unit": "100g", "price": 18.0, "cal": 345, "prot": 52.0, "fib": 13.0, "sug": 0.0, "veg": True,  "vegan": True,  "allergens": ["soy"]},
    {"name": "Paneer",         "unit": "100g", "price": 45.0, "cal": 265, "prot": 18.3, "fib": 0.0,  "sug": 1.2, "veg": True,  "vegan": False, "allergens": ["dairy"]},
    {"name": "Eggs",           "unit": "100g", "price": 14.0, "cal": 155, "prot": 13.0, "fib": 0.0,  "sug": 1.1, "veg": False, "vegan": False, "allergens": ["egg"]},
    {"name": "Chicken Breast", "unit": "100g", "price": 32.0, "cal": 165, "prot": 31.0, "fib": 0.0,  "sug": 0.0, "veg": False, "vegan": False, "allergens": []},
    {"name": "Curd / Dahi",    "unit": "100g", "price": 8.0,  "cal": 60,  "prot": 3.5,  "fib": 0.0,  "sug": 4.7, "veg": True,  "vegan": False, "allergens": ["dairy"]},
    {"name": "Rolled Oats",    "unit": "100g", "price": 16.0, "cal": 389, "prot": 17.0, "fib": 11.0, "sug": 0.0, "veg": True,  "vegan": True,  "allergens": ["gluten"]},
    {"name": "Spinach (Palak)","unit": "100g", "price": 6.0,  "cal": 23,  "prot": 2.9,  "fib": 2.2,  "sug": 0.4, "veg": True,  "vegan": True,  "allergens": []},
    {"name": "Whole Wheat Atta","unit":"100g", "price": 5.5,  "cal": 340, "prot": 13.0, "fib": 10.7, "sug": 0.4, "veg": True,  "vegan": True,  "allergens": ["gluten"]},
    {"name": "Peanuts",        "unit": "100g", "price": 18.0, "cal": 567, "prot": 26.0, "fib": 8.5,  "sug": 4.0, "veg": True,  "vegan": True,  "allergens": ["peanut"]},
    {"name": "Carrot",         "unit": "100g", "price": 5.0,  "cal": 41,  "prot": 0.9,  "fib": 2.8,  "sug": 4.7, "veg": True,  "vegan": True,  "allergens": []},
]


def _parse_first_number(raw: Any, default: float) -> float:
    """Extract first numeric value from strings like '70 kg', 'Family of 3', etc."""
    if raw is None:
        return default
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if math.isfinite(val) else default
    m = re.search(r"\d+(?:\.\d+)?", str(raw))
    return float(m.group(0)) if m else default


def _fit_damped_holt_prior(monthly_values: List[float]) -> Tuple[float, str]:
    """
    Predict next month's baseline spend from chronologically ordered historical
    monthly totals using Damped Holt's Exponential Smoothing when >= 3 months exist.
    """
    if not monthly_values:
        return 0.0, "Cold-Start Default"

    clean = [max(0.0, float(v)) for v in monthly_values if v is not None]
    if not clean:
        return 0.0, "Cold-Start Default"

    if len(clean) == 1:
        return clean[0], "Single-Month Prior"

    if len(clean) == 2:
        # Exponentially weighted 2-month average favoring the more recent month
        return 0.35 * clean[0] + 0.65 * clean[1], "EWMA (2-Month Prior)"

    if HOLT_AVAILABLE and len(clean) >= 3:
        try:
            init_method = "heuristic" if len(clean) < 6 else "estimated"
            model = ExponentialSmoothing(
                np.array(clean, dtype=np.float64),
                trend="add",
                damped_trend=True,
                seasonal=None,
                initialization_method=init_method,
            )
            fit = model.fit(optimized=True)
            pred = float(fit.forecast(1)[0])
            if math.isfinite(pred) and pred > 0:
                return pred, "Damped Holt Exponential Smoothing"
        except Exception:
            pass

    if len(clean) >= 3:
        # Exact mathematical Damped Holt state-space recursion (Gardner & McKenzie, 1985)
        alpha, beta, phi = 0.45, 0.25, 0.85
        level = clean[0]
        trend = clean[1] - clean[0]
        for y in clean[1:]:
            prev_level = level
            level = alpha * y + (1.0 - alpha) * (level + phi * trend)
            trend = beta * (level - prev_level) + (1.0 - beta) * (phi * trend)
        pred = max(0.0, level + phi * trend)
        if math.isfinite(pred) and pred > 0:
            return pred, "Damped Holt Exponential Smoothing"

    # Robust EWMA fallback
    weights = np.exp(np.linspace(-1.2, 0.0, len(clean)))
    weights /= weights.sum()
    return float(np.dot(clean, weights)), "Time-Decayed EWMA Prior"


def _compute_conformal_margin(
    monthly_values: List[float],
    point_forecast: float,
    confidence_z: float = 1.28,
) -> float:
    """
    Compute a distribution-free uncertainty margin from walk-forward residuals
    (falling back to MAD / empirical coefficient of variation for short histories).
    """
    if len(monthly_values) >= 4:
        residuals: List[float] = []
        for idx in range(2, len(monthly_values)):
            hist_slice = monthly_values[:idx]
            pred_i, _ = _fit_damped_holt_prior(hist_slice)
            residuals.append(abs(monthly_values[idx] - pred_i))
        if residuals:
            med = float(np.median(residuals))
            mad = float(np.median(np.abs(np.array(residuals) - med)))
            robust_scale = max(1.4826 * mad, med)
            if robust_scale > 0:
                return round(confidence_z * robust_scale, 2)

    if len(monthly_values) >= 2:
        std = float(np.std(monthly_values, ddof=1))
        if std > 0:
            return round(min(confidence_z * std, point_forecast * 0.40), 2)

    return round(point_forecast * 0.15, 2)


def classify_category_regimes(
    historical_cat_dates: Optional[Dict[str, List[date]]] = None,
    min_observations: int = 3,
    perishable_threshold_days: float = 10.0,
) -> Tuple[set, set, Dict[str, Dict[str, Any]]]:
    """
    Dynamically classify grocery categories into High-Frequency Perishables vs.
    Lumpy Bulk Staples from empirical inter-purchase intervals (SM-07 integration).
    Falls back to domain priors for cold-start categories (< min_observations).
    """
    perishables = set(PERISHABLE_CATEGORIES)
    staples = set(STAPLE_CATEGORIES)
    diagnostics: Dict[str, Dict[str, Any]] = {}

    if not historical_cat_dates:
        return perishables, staples, diagnostics

    for cat, raw_dates in historical_cat_dates.items():
        unique_dates = sorted({d for d in raw_dates if isinstance(d, date)})
        if len(unique_dates) >= min_observations:
            gaps = [
                float((unique_dates[i] - unique_dates[i - 1]).days)
                for i in range(1, len(unique_dates))
                if (unique_dates[i] - unique_dates[i - 1]).days > 0
            ]
            if gaps:
                med_gap = float(np.median(gaps))
                if med_gap <= perishable_threshold_days:
                    perishables.add(cat)
                    staples.discard(cat)
                    regime = "Perishable (Empirical)"
                else:
                    staples.add(cat)
                    perishables.discard(cat)
                    regime = "Staple (Empirical)"
                diagnostics[cat] = {
                    "regime": regime,
                    "medianGapDays": round(med_gap, 1),
                    "observations": len(unique_dates),
                }
                continue

        # Cold-start prior fallback
        default_regime = "Perishable (Prior)" if cat in perishables else "Staple (Prior)"
        diagnostics[cat] = {
            "regime": default_regime,
            "medianGapDays": None,
            "observations": len(unique_dates),
        }

    return perishables, staples, diagnostics


def forecast_monthly_spending(
    current_month_spend: float,
    current_cat_spend: Dict[str, float],
    historical_month_totals: List[float],
    historical_cat_monthly_avg: Dict[str, float],
    days_elapsed: int,
    days_in_month: int,
    using_historical_fallback: bool = False,
    historical_cat_dates: Optional[Dict[str, List[date]]] = None,
) -> Dict[str, Any]:
    """
    Hierarchical Shrinkage + Damped Holt Spending Forecaster.

    Dynamically classifies Perishables vs. Bulk Staples from empirical purchase
    intervals (falling back to domain priors), then shrinks early-month estimates
    toward the Damped Holt prior.
    """
    days_in_month = max(1, int(days_in_month))
    days_elapsed = max(1, min(int(days_elapsed), days_in_month))
    progress = days_elapsed / float(days_in_month)

    dyn_perishables, dyn_staples, regime_info = classify_category_regimes(historical_cat_dates)
    prior_total, prior_model_name = _fit_damped_holt_prior(historical_month_totals)

    if using_historical_fallback:
        # No receipts yet in the active calendar month: rely directly on Holt/EWMA prior
        projected_spend = round(max(0.0, prior_total), 2)
        perishable_proj = round(sum(
            historical_cat_monthly_avg.get(c, 0.0) for c in dyn_perishables
        ), 2)
        staple_proj = round(max(0.0, projected_spend - perishable_proj), 2)
        model_used = f"{prior_model_name} (No Current-Month Receipts)"
    else:
        # 1. Perishable run-rate component (scales with elapsed days)
        curr_perishable = sum(
            amt for cat, amt in current_cat_spend.items() if cat in dyn_perishables
        )
        curr_staple = sum(
            amt for cat, amt in current_cat_spend.items() if cat not in dyn_perishables
        )

        # If category breakdown wasn't populated (uncategorized receipts), classify half-and-half
        if current_month_spend > 0 and (curr_perishable + curr_staple) == 0:
            curr_perishable = current_month_spend * 0.65
            curr_staple = current_month_spend * 0.35

        # Shrink perishable burn-rate toward historical perishable baseline when early in month
        hist_perishable_avg = sum(
            historical_cat_monthly_avg.get(c, 0.0) for c in dyn_perishables
        )
        raw_perishable_proj = curr_perishable / progress
        if hist_perishable_avg > 0:
            perishable_proj = progress * raw_perishable_proj + (1.0 - progress) * hist_perishable_avg
        else:
            perishable_proj = raw_perishable_proj

        # 2. Staple restock component (do NOT scale linearly on Day 2!)
        hist_staple_avg = sum(
            amt for c, amt in historical_cat_monthly_avg.items() if c not in dyn_perishables
        )
        if hist_staple_avg > 0:
            # Expect remaining staple restocks only up to historical baseline weighted by remaining days
            remaining_staple_expected = max(0.0, hist_staple_avg - curr_staple) * (1.0 - progress)
            staple_proj = curr_staple + remaining_staple_expected
        else:
            # Without history, assume staples grow gently rather than linearly exploding
            staple_proj = curr_staple * (1.0 + 0.35 * (1.0 - progress))

        hierarchical_curr = perishable_proj + staple_proj

        # 3. Empirical Bayesian Shrinkage against overall Holt prior
        if prior_total > 0:
            shrinkage_w = math.sqrt(progress)  # Smoothly shifts weight from prior to current month
            projected_spend = shrinkage_w * hierarchical_curr + (1.0 - shrinkage_w) * prior_total
            model_used = f"Hierarchical Shrinkage + {prior_model_name}"
        else:
            projected_spend = hierarchical_curr
            model_used = "Hierarchical Perishable-Staple Decomposition"

        # Guarantee projection is never below actual spend already incurred
        projected_spend = round(max(current_month_spend, projected_spend), 2)
        perishable_proj = round(perishable_proj, 2)
        staple_proj = round(staple_proj, 2)

    margin = _compute_conformal_margin(historical_month_totals, projected_spend)
    low_bound = round(max(current_month_spend, projected_spend - margin), 2)
    high_bound = round(projected_spend + margin, 2)

    return {
        "projected_spend": projected_spend,
        "projected_low": low_bound,
        "projected_high": high_bound,
        "prior_spend": round(prior_total, 2),
        "perishable_projected": perishable_proj,
        "staple_projected": staple_proj,
        "shrinkage_weight": round(math.sqrt(progress), 3),
        "model_used": model_used,
        "perishable_categories": sorted(dyn_perishables),
        "regime_diagnostics": regime_info,
    }


def compute_personalized_rda(onboarding: Optional[Any]) -> Dict[str, Any]:
    """
    Compute personalized daily nutritional targets (Mifflin-St Jeor + Goal-adjusted
    protein + household multiplier) from UserOnboarding. Falls back cleanly to standard adult RDA.
    """
    base = {
        "calories_kcal": 2000.0,
        "protein_g": 50.0,
        "carbohydrates_g": 275.0,
        "fat_g": 65.0,
        "fiber_g": 28.0,
        "sugar_g": 45.0,
        "household_size": 1.0,
        "is_personalized": False,
    }
    if not onboarding:
        return base

    weight = _parse_first_number(getattr(onboarding, "weight", None), 65.0)
    height = _parse_first_number(getattr(onboarding, "height", None), 168.0)
    household_size = max(1.0, min(_parse_first_number(getattr(onboarding, "household_size", None), 1.0), 10.0))

    # Clamp plausible physiological ranges
    weight = min(max(weight, 35.0), 180.0)
    height = min(max(height, 120.0), 220.0)

    act_raw = str(getattr(onboarding, "activity_level", "") or "").lower()
    if "very" in act_raw or "athlete" in act_raw:
        act_mult = 1.725
    elif "active" in act_raw or "high" in act_raw:
        act_mult = 1.55
    elif "moderate" in act_raw or "light" in act_raw:
        act_mult = 1.375
    else:
        act_mult = 1.25

    # Standard Mifflin-St Jeor (neutral sex midpoint -78 to stay gender-agnostic if missing)
    bmr = (10.0 * weight) + (6.25 * height) - (5.0 * 28.0) - 78.0
    tdee = max(1400.0, min(round(bmr * act_mult, 0), 3800.0))

    goals_raw = str(getattr(onboarding, "goals", "") or "").lower()
    if "muscle" in goals_raw or "protein" in goals_raw:
        protein_g = round(weight * 1.6, 1)
    elif "healthy" in goals_raw or "fit" in goals_raw:
        protein_g = round(weight * 1.1, 1)
    else:
        protein_g = round(max(50.0, weight * 0.85), 1)

    carbs_g = round((tdee * 0.50) / 4.0, 1)
    fat_g = round((tdee * 0.28) / 9.0, 1)
    fiber_g = round(max(25.0, (tdee / 1000.0) * 14.0), 1)
    sugar_g = round((tdee * 0.10) / 4.0, 1)

    return {
        "calories_kcal": float(tdee),
        "protein_g": float(protein_g),
        "carbohydrates_g": float(carbs_g),
        "fat_g": float(fat_g),
        "fiber_g": float(fiber_g),
        "sugar_g": float(sugar_g),
        "household_size": household_size,
        "is_personalized": True,
    }


def forecast_weekly_nutrient_trends(
    weekly_records: List[Tuple[str, Dict[str, float], float]],
    decay_lambda: float = 0.25,
) -> Dict[str, Any]:
    """
    Time-Decayed Weighted Ridge Regression across weekly nutrient buckets.

    Args:
        weekly_records: Chronologically sorted list of
            (week_key, daily_nutrient_dict, healthy_score_pct).
        decay_lambda: Exponential recency decay rate per week.

    Returns:
        Predicted next-week daily values, weekly slope per nutrient, and trend label.
    """
    if not weekly_records:
        return {"has_trend": False, "model_used": "Insufficient History", "nutrients": {}}

    n = len(weekly_records)
    t_idx = np.arange(n, dtype=np.float64)
    ages = (n - 1) - t_idx
    weights = np.exp(-decay_lambda * ages)
    weights /= weights.sum()

    keys = ["calories_kcal", "protein_g", "carbohydrates_g", "fat_g", "fiber_g", "sugar_g"]
    nutrient_trends: Dict[str, Dict[str, Any]] = {}

    for k in keys:
        vals = np.array([rec[1].get(k, 0.0) for rec in weekly_records], dtype=np.float64)
        ewma_val = float(np.dot(vals, weights))

        slope = 0.0
        projected_next = ewma_val

        if n >= 3 and np.std(vals) > 1e-6:
            if RIDGE_AVAILABLE:
                reg = Ridge(alpha=1.5)
                reg.fit(t_idx.reshape(-1, 1), vals, sample_weight=weights)
                slope = float(reg.coef_[0])
                projected_next = max(0.0, float(reg.predict([[float(n)]])[0]))
            else:
                # Closed-form weighted linear regression fallback
                t_mean = float(np.dot(t_idx, weights))
                y_mean = ewma_val
                num = float(np.sum(weights * (t_idx - t_mean) * (vals - y_mean)))
                den = float(np.sum(weights * (t_idx - t_mean) ** 2)) + 1.5
                slope = num / den
                projected_next = max(0.0, y_mean + slope * (float(n) - t_mean))

            # Dampen extreme extrapolation on small n
            projected_next = 0.65 * projected_next + 0.35 * ewma_val

        rel_change = (slope / ewma_val * 100.0) if ewma_val > 1e-3 else 0.0
        if rel_change > 4.0:
            direction = "Increasing"
        elif rel_change < -4.0:
            direction = "Decreasing"
        else:
            direction = "Stable"

        nutrient_trends[k] = {
            "ewmaPerDay": round(ewma_val, 1),
            "projectedNextWeekPerDay": round(projected_next, 1),
            "weeklySlope": round(slope, 2),
            "direction": direction,
        }

    hbs_vals = np.array([rec[2] for rec in weekly_records], dtype=np.float64)
    hbs_ewma = float(np.dot(hbs_vals, weights))

    return {
        "has_trend": n >= 2,
        "weeks_analyzed": n,
        "model_used": "Time-Decayed Weighted Ridge Regression" if (n >= 3 and RIDGE_AVAILABLE) else "Exponentially Weighted Moving Average (EWMA)",
        "projectedHealthyScore": round(min(max(hbs_ewma, 0.0), 100.0), 1),
        "nutrients": nutrient_trends,
    }


def load_db_prescriptive_candidates(db: Any, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Build LP optimization candidates directly from the live FoodItem + Nutrition +
    HealthIndicators tables (priced via historical ReceiptItem unit prices when
    available, with category price priors otherwise), merged with the offline catalog.
    """
    merged: Dict[str, Dict[str, Any]] = {
        it["name"].lower(): dict(it) for it in PRESCRIPTIVE_FOOD_CATALOG
    }
    if db is None:
        return list(merged.values())

    CATEGORY_PRICE_PER_100G = {
        "fruits": 9.0, "vegetables": 6.0, "dairy": 14.0, "eggs": 14.0,
        "meat": 32.0, "seafood": 35.0, "pulses": 14.0, "grains": 8.0,
        "nuts": 25.0, "bakery": 10.0,
    }

    try:
        from sqlalchemy.orm import joinedload
        from app.database.postgres_client import FoodItem, Nutrition, Receipt, ReceiptItem

        hist_prices: Dict[int, List[float]] = defaultdict(list)
        if user_id is not None:
            rows = (
                db.query(ReceiptItem.matched_food_id, ReceiptItem.price)
                .join(Receipt, ReceiptItem.receipt_id == Receipt.receipt_id)
                .filter(Receipt.user_id == user_id, ReceiptItem.matched_food_id.isnot(None))
                .all()
            )
            for fid, p_raw in rows:
                p_val = _parse_first_number(p_raw, 0.0)
                if p_val > 0:
                    hist_prices[fid].append(p_val)

        foods = (
            db.query(FoodItem)
            .options(joinedload(FoodItem.nutrition), joinedload(FoodItem.health_indicators))
            .join(Nutrition, FoodItem.food_id == Nutrition.food_id)
            .filter((Nutrition.protein_g >= 2.0) | (Nutrition.fiber_g >= 2.0))
            .limit(60)
            .all()
        )
        for f in foods:
            n = f.nutrition
            h = f.health_indicators
            if h and h.is_processed:
                continue
            name = (f.display_name or f.canonical_name or "").strip()
            if not name:
                continue
            cat_l = (f.category or "").lower()
            default_p = CATEGORY_PRICE_PER_100G.get(cat_l, 15.0)
            if f.food_id in hist_prices:
                # Approximate per-100g unit price from median historical pack spend (assume ~500g pack avg)
                est_price = max(3.0, float(np.median(hist_prices[f.food_id])) / 5.0)
            else:
                est_price = default_p

            allergens = []
            if h and h.allergen:
                allergens = [a.strip().lower() for a in str(h.allergen).split(",") if a.strip()]

            merged[name.lower()] = {
                "name": name,
                "unit": "100g",
                "price": round(est_price, 1),
                "cal": float(n.calories_kcal or 0.0),
                "prot": float(n.protein_g or 0.0),
                "fib": float(n.fiber_g or 0.0),
                "sug": float(n.sugar_g or 0.0),
                "veg": bool(h.vegetarian) if (h and h.vegetarian is not None) else ("meat" not in cat_l and "seafood" not in cat_l and "egg" not in cat_l),
                "vegan": bool(h.vegan) if (h and h.vegan is not None) else ("dairy" not in cat_l and "meat" not in cat_l and "seafood" not in cat_l and "egg" not in cat_l),
                "allergens": allergens,
            }
    except Exception:
        pass

    return list(merged.values())


def optimize_basket_for_gaps(
    daily_gaps: Dict[str, float],
    food_preference: str = "",
    allergies: str = "",
    max_items: int = 3,
    custom_candidates: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Prescriptive Linear Programming Optimizer (`scipy.optimize.linprog` / HiGHS).

    Finds the minimum-cost grocery additions (in 100g units per week) that close
    the user's daily protein, fiber, and calorie gaps while respecting dietary
    preferences and allergens.
    """
    prot_gap = max(0.0, float(daily_gaps.get("protein_g", 0.0)))
    fib_gap = max(0.0, float(daily_gaps.get("fiber_g", 0.0)))
    cal_gap = max(0.0, float(daily_gaps.get("calories_kcal", 0.0)))

    if prot_gap < 2.0 and fib_gap < 2.0 and cal_gap < 150.0:
        return {"items": [], "estimated_weekly_cost": 0.0, "solver": "No Deficit", "candidatesEvaluated": 0}

    pref = (food_preference or "").lower()
    allergy_text = (allergies or "").lower()
    is_vegan = "vegan" in pref
    is_veg = ("veg" in pref and "non" not in pref) or is_vegan

    catalog = custom_candidates if custom_candidates else PRESCRIPTIVE_FOOD_CATALOG
    candidates = []
    for item in catalog:
        if is_vegan and not item["vegan"]:
            continue
        if is_veg and not item["veg"]:
            continue
        if any(a in allergy_text for a in item["allergens"]):
            continue
        candidates.append(item)

    if not candidates:
        return {"items": [], "estimated_weekly_cost": 0.0, "solver": "No Eligible Candidates", "candidatesEvaluated": 0}

    # Scale daily gaps to a 7-day weekly shopping basket, bounded to practical portions
    weekly_prot_req = min(prot_gap * 7.0, 250.0)
    weekly_fib_req = min(fib_gap * 7.0, 140.0)
    weekly_cal_req = min(cal_gap * 7.0, 4500.0)

    selected: List[Dict[str, Any]] = []
    solver_name = "Cost-Efficiency Ranking"

    if LINPROG_AVAILABLE:
        try:
            c = np.array([it["price"] for it in candidates], dtype=np.float64)
            A_ub = []
            b_ub = []
            if weekly_prot_req > 0:
                A_ub.append([-it["prot"] for it in candidates])
                b_ub.append(-weekly_prot_req)
            if weekly_fib_req > 0:
                A_ub.append([-it["fib"] for it in candidates])
                b_ub.append(-weekly_fib_req)
            if weekly_cal_req > 0:
                A_ub.append([-it["cal"] for it in candidates])
                b_ub.append(-weekly_cal_req)

            # Cap each food to max 500g (5 units of 100g) per week for dietary variety
            bounds = [(0.0, 5.0) for _ in candidates]
            res = linprog(c, A_ub=np.array(A_ub), b_ub=np.array(b_ub), bounds=bounds, method="highs")

            if res.success and res.x is not None:
                solver_name = "Linear Programming (Simplex / HiGHS)"
                paired = [
                    (candidates[i], float(res.x[i]))
                    for i in range(len(candidates))
                    if res.x[i] >= 0.35
                ]
                paired.sort(key=lambda pair: -(pair[1] * (pair[0]["prot"] + pair[0]["fib"])))
                for item, units in paired[:max_items]:
                    grams = int(round(units * 100 / 50.0) * 50)
                    grams = max(100, min(grams, 500))
                    scale = grams / 100.0
                    selected.append({
                        "name": item["name"],
                        "recommendedGrams": grams,
                        "estimatedCost": round(item["price"] * scale, 1),
                        "proteinAddedG": round(item["prot"] * scale, 1),
                        "fiberAddedG": round(item["fib"] * scale, 1),
                    })
        except Exception:
            selected = []

    if not selected:
        # Cost-efficiency fallback if LP problem was infeasible under strict single-week bounds
        scored = sorted(
            candidates,
            key=lambda it: -((it["prot"] * (1.0 if prot_gap > 0 else 0.2) + it["fib"] * (1.2 if fib_gap > 0 else 0.2)) / max(it["price"], 1.0)),
        )
        for item in scored[:max_items]:
            grams = 250
            scale = grams / 100.0
            selected.append({
                "name": item["name"],
                "recommendedGrams": grams,
                "estimatedCost": round(item["price"] * scale, 1),
                "proteinAddedG": round(item["prot"] * scale, 1),
                "fiberAddedG": round(item["fib"] * scale, 1),
            })

    total_cost = round(sum(s["estimatedCost"] for s in selected), 1)
    return {
        "items": selected,
        "estimated_weekly_cost": total_cost,
        "solver": solver_name,
        "candidatesEvaluated": len(candidates),
    }
