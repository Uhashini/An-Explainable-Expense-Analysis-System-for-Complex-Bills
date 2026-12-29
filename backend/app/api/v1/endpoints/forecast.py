"""
Spending Forecast endpoint — SM-FORECAST

Calculates a real spending forecast for a user based on their actual saved receipts.

Logic:
  1. Fetch all receipts for the user from DB.
  2. Split into: current-month receipts vs. historical (prior months).
  3. Current-month total = sum of this month's receipt totals.
  4. Daily burn rate = current_month_total / days_elapsed_so_far.
  5. Projected month total = daily_burn_rate × total_days_in_month.
  6. Monthly budget = rolling 3-month average (or fixed fallback if < 3 months of data).
  7. Category breakdown: join ReceiptItem → FoodItem to get category,
     sum item prices per category for the current month.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, date
import calendar
from collections import defaultdict
from typing import List, Optional

from app.database.postgres_client import (
    get_db, Receipt, ReceiptItem, FoodItem, UserProfile, UserOnboarding
)
from app.services.forecasting_engine import (
    PERISHABLE_CATEGORIES,
    forecast_monthly_spending,
)

router = APIRouter()


def _parse_date(raw) -> Optional[date]:
    """Safely parse a receipt date (string or date) into a date object."""
    if raw is None:
        return None
    if isinstance(raw, (datetime, date)):
        return raw if isinstance(raw, date) else raw.date()
    raw = str(raw).strip()
    if not raw or "unknown" in raw.lower() or "tmrw" in raw.lower():
        return None
    # Strip timestamp if present (e.g. '2025-09-01 23:59:36')
    date_part = raw.split(' ')[0].split('T')[0]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(date_part, fmt).date()
        except ValueError:
            continue
    return None


def _safe_float(val, default=0.0) -> float:
    """Parse a potentially string-formatted price to float."""
    if val is None:
        return default
    try:
        return float(str(val).replace(",", "").replace("₹", "").replace("Rs", "").strip())
    except (ValueError, TypeError):
        return default


# Category colour palette — consistent with app brand colours
CATEGORY_COLORS = {
    "Fruits":        "#4CAF50",
    "Vegetables":    "#8BC34A",
    "Dairy":         "#94B6EF",   # COLORS.secondary
    "Eggs":          "#FFC107",
    "Meat":          "#E91E63",
    "Seafood":       "#00BCD4",
    "Snacks":        "#990808",   # COLORS.primary
    "Beverages":     "#FF5722",
    "Grains":        "#E6E279",   # COLORS.accent
    "Pulses":        "#CDDC39",
    "Spices":        "#FF9800",
    "Oils":          "#795548",
    "Bakery":        "#9C27B0",
    "Frozen":        "#607D8B",
    "Personal Care": "#F06292",
    "Household":     "#78909C",
    "Other":         "#9E9E9E",
}

# Normalise FoodItem.category → our display buckets
CATEGORY_MAP = {
    "fruit":          "Fruits",
    "fruits":         "Fruits",
    "vegetable":      "Vegetables",
    "vegetables":     "Vegetables",
    "dairy":          "Dairy",
    "milk":           "Dairy",
    "cheese":         "Dairy",
    "egg":            "Eggs",
    "eggs":           "Eggs",
    "meat":           "Meat",
    "poultry":        "Meat",
    "chicken":        "Meat",
    "fish":           "Seafood",
    "seafood":        "Seafood",
    "snack":          "Snacks",
    "snacks":         "Snacks",
    "chips":          "Snacks",
    "beverage":       "Beverages",
    "beverages":      "Beverages",
    "drink":          "Beverages",
    "juice":          "Beverages",
    "grain":          "Grains",
    "grains":         "Grains",
    "rice":           "Grains",
    "wheat":          "Grains",
    "bread":          "Bakery",
    "bakery":         "Bakery",
    "pulse":          "Pulses",
    "pulses":         "Pulses",
    "lentil":         "Pulses",
    "dal":            "Pulses",
    "spice":          "Spices",
    "spices":         "Spices",
    "oil":            "Oils",
    "oils":           "Oils",
    "frozen":         "Frozen",
    "personal care":  "Personal Care",
    "household":      "Household",
}


def _normalise_category(raw_category: Optional[str]) -> str:
    if not raw_category:
        return "Other"
    key = raw_category.strip().lower()
    # Direct match
    if key in CATEGORY_MAP:
        return CATEGORY_MAP[key]
    # Partial match
    for k, v in CATEGORY_MAP.items():
        if k in key:
            return v
    return raw_category.strip().title() if raw_category.strip() else "Other"


@router.get("/forecast/{user_id}")
def get_spending_forecast(user_id: int, db: Session = Depends(get_db)):
    """
    Return a real spending forecast for the dashboard card.

    Response:
    {
      "month":           "OCTOBER",
      "year":            2026,
      "goal":            "SAVE MONEY",
      "currentSpend":    4200.0,       # actual this month so far
      "projectedSpend":  8100.0,       # projected by end of month
      "budget":          7500.0,       # 3-month rolling average (or fallback)
      "budgetUsedPct":   1.08,         # projectedSpend / budget
      "daysElapsed":     13,
      "daysInMonth":     31,
      "suggestion":      "...",
      "categories": [
        { "name": "Snacks", "projected": 2200, "budget": 1500, "color": "#990808" },
        ...
      ],
      "hasSufficientData": true
    }
    """
    # ── 0. Verify user exists ────────────────────────────────────────────────
    user = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Fetch onboarding for user-declared budget and goals
    onboarding = db.query(UserOnboarding).filter(UserOnboarding.user_id == user_id).first()
    declared_budget = float(onboarding.monthly_budget) if onboarding and onboarding.monthly_budget else None
    user_goals_raw = onboarding.goals if onboarding and onboarding.goals else ""
    # Pick the primary goal (first one listed) for display, normalise to uppercase
    primary_goal = user_goals_raw.split(",")[0].strip().upper() if user_goals_raw.strip() else "SAVE MONEY"

    # ── 1. Fetch all receipts ────────────────────────────────────────────────
    all_receipts = (
        db.query(Receipt)
        .filter(Receipt.user_id == user_id)
        .all()
    )

    today = date.today()
    curr_month = today.month
    curr_year = today.year
    days_in_month = calendar.monthrange(curr_year, curr_month)[1]
    days_elapsed = today.day  # days passed including today

    # ── 2. Split into current-month vs. historical ───────────────────────────
    current_month_receipts: List[Receipt] = []
    historical_receipts: List[Receipt] = []
    historical_by_month: dict = defaultdict(float)  # "YYYY-MM" → total spend

    for r in all_receipts:
        d = _parse_date(r.date)
        amt = _safe_float(r.total_amount)
        if d and d.year == curr_year and d.month == curr_month:
            current_month_receipts.append(r)
        elif d:
            key = f"{d.year}-{d.month:02d}"
            historical_by_month[key] += amt
            historical_receipts.append(r)
        else:
            historical_receipts.append(r)

    current_month_total = sum(_safe_float(r.total_amount) for r in current_month_receipts)
    using_historical_fallback = not (days_elapsed > 0 and current_month_total > 0)

    # ── 3. Batch-query items for both current & historical category baselines ─
    all_receipt_ids = [r.receipt_id for r in all_receipts]
    all_items = (
        db.query(ReceiptItem)
        .filter(ReceiptItem.receipt_id.in_(all_receipt_ids))
        .all()
    ) if all_receipt_ids else []

    food_ids = list({it.matched_food_id for it in all_items if it.matched_food_id})
    foods_by_id = {}
    if food_ids:
        foods = db.query(FoodItem).filter(FoodItem.food_id.in_(food_ids)).all()
        foods_by_id = {f.food_id: f for f in foods}

    curr_receipt_id_set = {r.receipt_id for r in current_month_receipts}
    receipt_date_map = {r.receipt_id: _parse_date(r.date) for r in all_receipts}
    curr_category_spend: dict = defaultdict(float)
    hist_category_totals: dict = defaultdict(float)
    hist_category_dates: dict = defaultdict(list)

    for item in all_items:
        item_price = _safe_float(item.price)
        if item_price == 0.0:
            item_price = _safe_float(item.rate)

        category = "Other"
        if item.matched_food_id and item.matched_food_id in foods_by_id:
            food = foods_by_id[item.matched_food_id]
            if food and food.category:
                category = _normalise_category(food.category)

        if item.receipt_id in curr_receipt_id_set:
            curr_category_spend[category] += item_price
        else:
            hist_category_totals[category] += item_price
            r_dt = receipt_date_map.get(item.receipt_id)
            if r_dt:
                hist_category_dates[category].append(r_dt)

    num_hist_months = max(len(historical_by_month), 1)
    hist_cat_monthly_avg = {
        cat: amt / num_hist_months for cat, amt in hist_category_totals.items()
    }

    # Chronological historical monthly totals for Damped Holt prior
    sorted_hist_months = sorted(historical_by_month.keys())
    hist_month_series = [historical_by_month[m] for m in sorted_hist_months]

    # If receipts have unparseable dates (no YYYY-MM keys), synthesize a baseline prior
    if not hist_month_series and all_receipts and using_historical_fallback:
        avg_per_receipt = sum(_safe_float(r.total_amount) for r in all_receipts) / len(all_receipts)
        hist_month_series = [avg_per_receipt * 4.0]

    # ── 4. Run Hierarchical Shrinkage + Damped Holt ML Forecaster ────────────
    ml_forecast = forecast_monthly_spending(
        current_month_spend=current_month_total,
        current_cat_spend=dict(curr_category_spend),
        historical_month_totals=hist_month_series,
        historical_cat_monthly_avg=hist_cat_monthly_avg,
        days_elapsed=days_elapsed,
        days_in_month=days_in_month,
        using_historical_fallback=using_historical_fallback,
        historical_cat_dates=dict(hist_category_dates),
    )
    projected_spend = ml_forecast["projected_spend"] if all_receipts else 0.0
    dyn_perishable_set = set(ml_forecast.get("perishable_categories", PERISHABLE_CATEGORIES))

    # ── 5. Determine budget ───────────────────────────────────────────────────
    # Priority: (1) user's declared monthly budget from onboarding,
    #           (2) rolling 3-month average of historical spend (fallback),
    #           (3) 90% of projected if no history at all.
    if declared_budget and declared_budget > 0:
        budget = declared_budget
    else:
        recent_months = sorted_hist_months[-3:]
        if recent_months:
            budget = round(sum(historical_by_month[m] for m in recent_months) / len(recent_months), 2)
        elif projected_spend > 0:
            budget = round(projected_spend * 0.90, 2)
        else:
            budget = 0.0

    budget_used_pct = round(projected_spend / budget, 4) if budget > 0 else 0.0

    # ── 6. Per-category projection & historical budget allocation ─────────────
    active_cat_spend = curr_category_spend if (not using_historical_fallback and curr_category_spend) else hist_cat_monthly_avg
    progress = days_elapsed / days_in_month if days_in_month > 0 else 1.0
    total_hist_cat_avg = sum(hist_cat_monthly_avg.values())
    total_active_cat = sum(active_cat_spend.values()) or 1.0

    categories = []
    for cat_name, cat_actual in sorted(active_cat_spend.items(), key=lambda x: -x[1]):
        if using_historical_fallback:
            cat_projected = round(cat_actual, 2)
        elif cat_name in dyn_perishable_set:
            # Perishables scale with elapsed month progress, shrunk toward historical mean
            raw_cat_proj = cat_actual / progress if progress > 0 else cat_actual
            hist_c = hist_cat_monthly_avg.get(cat_name, 0.0)
            cat_projected = round(progress * raw_cat_proj + (1.0 - progress) * hist_c, 2) if hist_c > 0 else round(raw_cat_proj, 2)
        else:
            # Staples are lumpy bulk purchases: add remaining expected restock rather than scaling linearly
            hist_c = hist_cat_monthly_avg.get(cat_name, 0.0)
            cat_projected = round(cat_actual + max(0.0, hist_c - cat_actual) * (1.0 - progress), 2) if hist_c > 0 else round(cat_actual * (1.0 + 0.35 * (1.0 - progress)), 2)

        # Allocate category budget from historical share when available (fixes circular self-scaling bug)
        if total_hist_cat_avg > 0 and cat_name in hist_cat_monthly_avg:
            cat_share = hist_cat_monthly_avg[cat_name] / total_hist_cat_avg
        else:
            cat_share = cat_actual / total_active_cat

        cat_budget = round(budget * cat_share, 2) if budget > 0 else cat_projected
        categories.append({
            "name":      cat_name,
            "projected": cat_projected,
            "budget":    cat_budget,
            "color":     CATEGORY_COLORS.get(cat_name, "#9E9E9E"),
        })

    # ── 7. Generate a smart suggestion ───────────────────────────────────────
    over_budget_cats = sorted(
        [c for c in categories if c["projected"] > c["budget"]],
        key=lambda c: -(c["projected"] - c["budget"]),
    )
    diff = round(projected_spend - budget, 2)

    if not all_receipts:
        suggestion = "Start uploading receipts to get a personalised spending forecast for this month."
    elif projected_spend == 0.0:
        suggestion = "No spending recorded this month yet. Upload a receipt to start tracking."
    elif using_historical_fallback:
        suggestion = (
            f"Based on {ml_forecast['model_used']}, you're projected to spend "
            f"₹{projected_spend:,.0f} (80% range: ₹{ml_forecast['projected_low']:,.0f}–₹{ml_forecast['projected_high']:,.0f})."
        )
    elif over_budget_cats:
        top_cat = over_budget_cats[0]["name"]
        savings = round(over_budget_cats[0]["projected"] - over_budget_cats[0]["budget"], 2)
        suggestion = (
            f"Your {top_cat} spending is pacing ₹{savings:,.0f} above its historical budget share. "
            "Consider switching to cheaper alternatives or bulk packs."
        )
    elif diff < 0:
        suggestion = (
            f"Great job! You're on track to be ₹{abs(diff):,.0f} under budget this month "
            f"(80% range: ₹{ml_forecast['projected_low']:,.0f}–₹{ml_forecast['projected_high']:,.0f})."
        )
    else:
        suggestion = "Your spending looks balanced this month. Keep tracking receipts for tighter prediction bounds."

    latest_hist_month = sorted_hist_months[-1] if sorted_hist_months else None
    total_all_spend = round(sum(_safe_float(r.total_amount) for r in all_receipts), 2)
    latest_month_spend = round(historical_by_month[latest_hist_month], 2) if latest_hist_month else total_all_spend
    effective_spend = round(current_month_total, 2) if current_month_total > 0 else latest_month_spend

    month_name = today.strftime("%B").upper()

    return {
        "month":                    month_name,
        "year":                     curr_year,
        "goal":                     primary_goal,
        "goals":                    user_goals_raw,
        "currentSpend":             round(current_month_total, 2),
        "effectiveSpend":           effective_spend,
        "latestMonthSpend":         latest_month_spend,
        "totalSpend":               total_all_spend,
        "projectedSpend":           projected_spend,
        "budget":                   budget,
        "declaredBudget":           declared_budget,
        "budgetUsedPct":            budget_used_pct,
        "daysElapsed":              days_elapsed,
        "daysInMonth":              days_in_month,
        "suggestion":               suggestion,
        "categories":               categories,
        "hasSufficientData":        len(all_receipts) > 0,
        "totalReceipts":            len(all_receipts),
        "currentMonthCount":        len(current_month_receipts),
        "usingHistoricalFallback":  using_historical_fallback,
        "modelUsed":                ml_forecast["model_used"],
        "forecastInterval": {
            "low":  ml_forecast["projected_low"],
            "high": ml_forecast["projected_high"],
            "confidence": 0.80,
        },
        "forecastBreakdown": {
            "perishableProjected": ml_forecast["perishable_projected"],
            "stapleProjected":     ml_forecast["staple_projected"],
            "priorSpend":          ml_forecast["prior_spend"],
            "shrinkageWeight":     ml_forecast["shrinkage_weight"],
            "regimeDiagnostics":   ml_forecast.get("regime_diagnostics", {}),
        },
    }
