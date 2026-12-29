"""
Comprehensive Empirical Benchmark Suite for Pantrix Forecasting & Optimization
=============================================================================

Benchmarks all 3 analytical innovations with latency measurements:
1. Spending Forecast: Walk-forward expanding-window backtest comparing Naive
   Linear Burn-Rate vs. Hierarchical Shrinkage + Damped Holt.
2. Nutrition Trajectory: Time-Decayed Weighted Ridge vs. Unweighted All-Time
   Average under a multi-week dietary improvement shift.
3. Prescriptive Food Fix: HiGHS Linear Programming (`linprog`) vs. Naive
   Single-Item Greedy Selection on cost to close protein + fiber deficits.

Usage:
    python backend/evaluate_forecast.py
"""

import os
import sys
import time
import numpy as np

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.services.forecasting_engine import (
    PRESCRIPTIVE_FOOD_CATALOG,
    forecast_monthly_spending,
    forecast_weekly_nutrient_trends,
    optimize_basket_for_gaps,
)


def _simulate_user_year(seed: int = 42, months: int = 12):
    rng = np.random.default_rng(seed)
    records = []
    for m in range(months):
        trend = 5500.0 + 110.0 * m + 400.0 * np.sin(m / 2.0)
        staple_total = float(np.clip(rng.normal(trend * 0.42, 320.0), 1200.0, 4200.0))
        perishable_total = float(np.clip(rng.normal(trend * 0.58, 350.0), 1800.0, 5200.0))
        actual_total = round(staple_total + perishable_total, 2)

        snapshots = {}
        for day in (3, 12, 22):
            frac = day / 30.0
            staple_seen = staple_total * (0.85 if day >= 2 else 0.4) + (staple_total * 0.15 * frac)
            perishable_seen = perishable_total * np.clip(frac + rng.normal(0.0, 0.04), 0.05, 1.0)
            cat_seen = {
                "Grains": round(staple_seen * 0.65, 2),
                "Oils": round(staple_seen * 0.35, 2),
                "Vegetables": round(perishable_seen * 0.55, 2),
                "Dairy": round(perishable_seen * 0.45, 2),
            }
            snapshots[day] = {
                "spend_so_far": round(staple_seen + perishable_seen, 2),
                "cat_so_far": cat_seen,
            }

        records.append({
            "month_idx": m,
            "actual_total": actual_total,
            "actual_cats": {
                "Grains": staple_total * 0.65,
                "Oils": staple_total * 0.35,
                "Vegetables": perishable_total * 0.55,
                "Dairy": perishable_total * 0.45,
            },
            "snapshots": snapshots,
        })
    return records


def benchmark_spending_forecast():
    all_users = [_simulate_user_year(seed=s, months=12) for s in (7, 21, 42, 84, 99)]

    print("=" * 78)
    print("1. SPENDING FORECAST: WALK-FORWARD EXPANDING-WINDOW EVALUATION")
    print("=" * 78)

    overall_naive_err, overall_ml_err, overall_actuals, covered_80 = [], [], [], []
    latencies_ms = []

    for checkpoint_day in (3, 12, 22):
        naive_errs, ml_errs, actuals = [], [], []
        for user_months in all_users:
            for t in range(3, len(user_months)):
                hist = user_months[:t]
                curr = user_months[t]
                actual = curr["actual_total"]
                snap = curr["snapshots"][checkpoint_day]
                hist_totals = [h["actual_total"] for h in hist]
                hist_cat_avg = {
                    cat: float(np.mean([h["actual_cats"][cat] for h in hist]))
                    for cat in ("Grains", "Oils", "Vegetables", "Dairy")
                }

                naive_pred = (snap["spend_so_far"] / checkpoint_day) * 30.0

                t0 = time.perf_counter()
                ml_res = forecast_monthly_spending(
                    current_month_spend=snap["spend_so_far"],
                    current_cat_spend=snap["cat_so_far"],
                    historical_month_totals=hist_totals,
                    historical_cat_monthly_avg=hist_cat_avg,
                    days_elapsed=checkpoint_day,
                    days_in_month=30,
                    using_historical_fallback=False,
                )
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

                naive_errs.append(actual - naive_pred)
                ml_errs.append(actual - ml_res["projected_spend"])
                actuals.append(actual)
                covered_80.append(ml_res["projected_low"] <= actual <= ml_res["projected_high"])

        naive_arr, ml_arr, act_arr = np.array(naive_errs), np.array(ml_errs), np.array(actuals)
        naive_mae = float(np.mean(np.abs(naive_arr)))
        ml_mae = float(np.mean(np.abs(ml_arr)))
        naive_wape = float(np.sum(np.abs(naive_arr)) / np.sum(act_arr) * 100.0)
        ml_wape = float(np.sum(np.abs(ml_arr)) / np.sum(act_arr) * 100.0)
        print(f"Day {checkpoint_day:2d} | Naive MAE: Rs.{naive_mae:8.1f} ({naive_wape:6.2f}%) | ML MAE: Rs.{ml_mae:6.1f} ({ml_wape:5.2f}%) | Gain: {(naive_mae-ml_mae)/naive_mae*100:+.1f}%")

        overall_naive_err.extend(naive_errs)
        overall_ml_err.extend(ml_errs)
        overall_actuals.extend(actuals)

    o_n, o_m, o_a = np.array(overall_naive_err), np.array(overall_ml_err), np.array(overall_actuals)
    print(f"OVERALL (n={len(o_a)}): Naive MAE Rs.{np.mean(np.abs(o_n)):,.1f} (WAPE {np.sum(np.abs(o_n))/np.sum(o_a)*100:.2f}%) "
          f"vs ML MAE Rs.{np.mean(np.abs(o_m)):,.1f} (WAPE {np.sum(np.abs(o_m))/np.sum(o_a)*100:.2f}%)")
    print(f"80% Conformal Coverage: {np.mean(covered_80)*100:.1f}% | Mean CPU Latency: {np.mean(latencies_ms):.2f} ms/call")


def benchmark_nutrition_trajectory():
    print("\n" + "=" * 78)
    print("2. NUTRITION TRAJECTORY: WEIGHTED RIDGE VS STATIC LIFETIME AVERAGE")
    print("=" * 78)

    # Simulate 20 users shifting from low-protein diet (~38g) toward ~74g over 8 weeks
    rng = np.random.default_rng(123)
    static_errs, ridge_errs, latencies_ms = [], [], []

    for _ in range(20):
        true_curve = [38, 40, 42, 48, 55, 62, 68, 73]
        noisy_obs = [max(20.0, v + float(rng.normal(0.0, 2.5))) for v in true_curve]
        next_true = 77.0

        weekly_recs = [
            (f"2026-W{30+i}", {"calories_kcal": 1900, "protein_g": noisy_obs[i], "carbohydrates_g": 230, "fat_g": 55, "fiber_g": 22, "sugar_g": 30}, 70.0)
            for i in range(len(noisy_obs))
        ]
        static_avg = float(np.mean(noisy_obs))

        t0 = time.perf_counter()
        res = forecast_weekly_nutrient_trends(weekly_recs)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        ridge_pred = res["nutrients"]["protein_g"]["projectedNextWeekPerDay"]
        static_errs.append(abs(next_true - static_avg))
        ridge_errs.append(abs(next_true - ridge_pred))

    s_mae, r_mae = float(np.mean(static_errs)), float(np.mean(ridge_errs))
    print(f"Static All-Time Average MAE : {s_mae:.2f} g/day")
    print(f"Time-Decayed Weighted Ridge : {r_mae:.2f} g/day ({(s_mae - r_mae)/s_mae*100:+.1f}% error reduction)")
    print(f"Mean CPU Latency            : {np.mean(latencies_ms):.2f} ms/call")


def benchmark_prescriptive_optimizer():
    print("\n" + "=" * 78)
    print("3. PRESCRIPTIVE FOOD FIX: HIGHS LINEAR PROGRAMMING VS GREEDY HEURISTIC")
    print("=" * 78)

    scenarios = [
        {"protein_g": 25.0, "fiber_g": 10.0, "calories_kcal": 0.0, "pref": "Vegetarian"},
        {"protein_g": 20.0, "fiber_g": 12.0, "calories_kcal": 300.0, "pref": "Vegan"},
        {"protein_g": 30.0, "fiber_g": 8.0, "calories_kcal": 0.0, "pref": "Non-Vegetarian"},
    ]
    lp_costs, greedy_costs, latencies_ms = [], [], []

    for sc in scenarios:
        gaps = {k: sc[k] for k in ("protein_g", "fiber_g", "calories_kcal")}
        t0 = time.perf_counter()
        lp_res = optimize_basket_for_gaps(daily_gaps=gaps, food_preference=sc["pref"])
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        # Compare against greedy top protein-per-rupee item scaled to meet both weekly gaps
        req_p, req_f = gaps["protein_g"] * 7.0, gaps["fiber_g"] * 7.0
        elig = [
            it for it in PRESCRIPTIVE_FOOD_CATALOG
            if not (sc["pref"] == "Vegan" and not it["vegan"])
            and not (sc["pref"] == "Vegetarian" and not it["veg"])
        ]
        # Naive greedy buys highest-protein item + highest-fiber item separately
        best_p = max(elig, key=lambda x: x["prot"] / x["price"])
        best_f = max(elig, key=lambda x: x["fib"] / x["price"])
        greedy_cost = (req_p / max(best_p["prot"], 1.0)) * best_p["price"] + (req_f / max(best_f["fib"], 1.0)) * best_f["price"]

        lp_cost = lp_res["estimated_weekly_cost"]
        lp_costs.append(lp_cost)
        greedy_costs.append(greedy_cost)
        print(f"Scenario ({sc['pref']:14s}) | Greedy Cost: Rs.{greedy_cost:6.1f}/wk | LP Optimal: Rs.{lp_cost:6.1f}/wk | Solver: {lp_res['solver']}")

    print(f"Mean LP Solver Latency: {np.mean(latencies_ms):.2f} ms/call")


if __name__ == "__main__":
    benchmark_spending_forecast()
    benchmark_nutrition_trajectory()
    benchmark_prescriptive_optimizer()
