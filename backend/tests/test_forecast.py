"""
Unit tests for Pantrix ML Forecasting & Prescriptive Optimization Engine.

Covers:
  - Hierarchical Perishable-vs-Staple decomposition & Day-2 bulk spike shrinkage
  - Damped Holt Exponential Smoothing prior & 80% Conformal prediction interval
  - Personalized Mifflin-St Jeor RDA & household-size scaling
  - Time-Decayed Weighted Ridge weekly nutrient trajectory forecasting
  - Linear Programming (HiGHS) minimum-cost gap-closing basket optimizer
"""

from types import SimpleNamespace
import pytest

from app.services.forecasting_engine import (
    classify_category_regimes,
    forecast_monthly_spending,
    compute_personalized_rda,
    forecast_weekly_nutrient_trends,
    load_db_prescriptive_candidates,
    optimize_basket_for_gaps,
)


class TestHierarchicalSpendingForecast:
    def test_dynamic_regime_classifier_learns_from_intervals(self):
        from datetime import date, timedelta
        base = date(2026, 1, 1)
        # Snacks bought every 3 days (empirical Perishable); Beverages bought every 28 days (empirical Staple)
        cat_dates = {
            "CustomFrequent": [base + timedelta(days=i * 3) for i in range(5)],
            "CustomLumpy": [base + timedelta(days=i * 28) for i in range(4)],
        }
        perish, staples, diag = classify_category_regimes(cat_dates)
        assert "CustomFrequent" in perish
        assert "CustomLumpy" in staples
        assert diag["CustomFrequent"]["regime"] == "Perishable (Empirical)"
        assert diag["CustomLumpy"]["regime"] == "Staple (Empirical)"

    def test_day2_bulk_staple_does_not_explode(self):
        """A ₹3,000 bulk Grains/Oils shop on Day 2 must NOT project ₹45,000 (15x)!"""
        res = forecast_monthly_spending(
            current_month_spend=3200.0,
            current_cat_spend={"Grains": 2000.0, "Oils": 1000.0, "Vegetables": 200.0},
            historical_month_totals=[5800.0, 6100.0, 5950.0, 6200.0],
            historical_cat_monthly_avg={"Grains": 1800.0, "Oils": 900.0, "Vegetables": 1800.0, "Dairy": 1500.0},
            days_elapsed=2,
            days_in_month=30,
            using_historical_fallback=False,
        )
        # Naive burn-rate would be 3200 / 2 * 30 = 48,000; our hierarchical model must stay realistic
        assert res["projected_spend"] < 12000.0
        assert res["projected_spend"] >= 3200.0
        assert res["projected_low"] <= res["projected_spend"] <= res["projected_high"]
        assert "Holt" in res["model_used"]

    def test_historical_fallback_uses_holt_prior(self):
        res = forecast_monthly_spending(
            current_month_spend=0.0,
            current_cat_spend={},
            historical_month_totals=[5000.0, 5500.0, 6000.0, 6400.0],
            historical_cat_monthly_avg={"Vegetables": 2000.0, "Dairy": 1500.0, "Grains": 2500.0},
            days_elapsed=10,
            days_in_month=30,
            using_historical_fallback=True,
        )
        assert res["projected_spend"] > 5000.0
        assert res["projected_low"] > 0
        assert res["projected_high"] >= res["projected_spend"]


class TestNutritionTrajectoryAndOptimizer:
    def test_personalized_rda_muscle_goal_and_household(self):
        onboarding = SimpleNamespace(
            weight="75 kg",
            height="178 cm",
            activity_level="Very Active",
            goals="Gain Muscle",
            household_size="3",
        )
        rda = compute_personalized_rda(onboarding)
        assert rda["is_personalized"] is True
        assert rda["household_size"] == 3.0
        assert rda["protein_g"] == pytest.approx(75.0 * 1.6, rel=0.05)
        assert rda["calories_kcal"] > 2200.0

    def test_weighted_ridge_detects_upward_protein_trend(self):
        weekly_records = [
            ("2026-W40", {"calories_kcal": 1800, "protein_g": 40.0, "carbohydrates_g": 220, "fat_g": 55, "fiber_g": 18, "sugar_g": 30}, 65.0),
            ("2026-W41", {"calories_kcal": 1850, "protein_g": 50.0, "carbohydrates_g": 225, "fat_g": 56, "fiber_g": 20, "sugar_g": 28}, 70.0),
            ("2026-W42", {"calories_kcal": 1920, "protein_g": 62.0, "carbohydrates_g": 230, "fat_g": 58, "fiber_g": 24, "sugar_g": 25}, 78.0),
            ("2026-W43", {"calories_kcal": 1980, "protein_g": 72.0, "carbohydrates_g": 235, "fat_g": 58, "fiber_g": 27, "sugar_g": 22}, 84.0),
        ]
        trend = forecast_weekly_nutrient_trends(weekly_records)
        assert trend["has_trend"] is True
        assert trend["nutrients"]["protein_g"]["direction"] == "Increasing"
        assert trend["nutrients"]["protein_g"]["weeklySlope"] > 0
        assert trend["nutrients"]["protein_g"]["projectedNextWeekPerDay"] > 60.0

    def test_linear_programming_optimizer_respects_vegan_and_allergies(self):
        plan = optimize_basket_for_gaps(
            daily_gaps={"protein_g": 22.0, "fiber_g": 8.0, "calories_kcal": 0.0},
            food_preference="Vegan",
            allergies="Peanut, Soy",
            max_items=3,
        )
        assert len(plan["items"]) > 0
        assert plan["estimated_weekly_cost"] > 0
        names = [it["name"].lower() for it in plan["items"]]
        # Must exclude non-vegan and allergic items
        for forbidden in ["egg", "chicken", "paneer", "curd", "soya", "peanut"]:
            assert all(forbidden not in n for n in names)


class TestForecastEndpointsIntegration:
    def test_spending_and_nutrition_endpoints_end_to_end(self):
        from datetime import date, timedelta
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.database.postgres_client import (
            Base, UserProfile, UserOnboarding, Receipt, ReceiptItem,
        )
        from app.api.v1.endpoints.forecast import get_spending_forecast
        from app.api.v1.endpoints.nutrition_forecast import get_nutrition_forecast

        eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng)
        db = Session()

        try:
            user = UserProfile(user_id=1, name="Alex", email="alex@test.com", password_hash="x")
            db.add(user)
            db.add(UserOnboarding(
                user_id=1,
                weight="70 kg",
                height="175 cm",
                activity_level="Moderate",
                goals="Save Money, Gain Muscle",
                food_preference="Vegetarian",
                allergies="Peanuts",
                household_size="1",
                monthly_budget=6000.0,
            ))

            today = date.today()
            # Historical receipts across 3 prior months
            for m_back in (1, 2, 3):
                d = (today.replace(day=15) - timedelta(days=30 * m_back)).strftime("%Y-%m-%d")
                r = Receipt(user_id=1, merchant_name="DMart", date=d, total_amount=5800.0 + m_back * 100)
                db.add(r)
                db.flush()
                db.add(ReceiptItem(receipt_id=r.receipt_id, name="Milk 1L", quantity="1 L", price="60"))
                db.add(ReceiptItem(receipt_id=r.receipt_id, name="Wheat Atta 5kg", quantity="5 kg", price="280"))

            # Current month receipt on day 2
            curr_d = today.replace(day=min(today.day, 2)).strftime("%Y-%m-%d")
            r_curr = Receipt(user_id=1, merchant_name="Reliance Fresh", date=curr_d, total_amount=2200.0)
            db.add(r_curr)
            db.flush()
            db.add(ReceiptItem(receipt_id=r_curr.receipt_id, name="Rice 5kg", quantity="5 kg", price="450"))
            db.add(ReceiptItem(receipt_id=r_curr.receipt_id, name="Spinach 500g", quantity="500 g", price="40"))
            db.add(ReceiptItem(receipt_id=r_curr.receipt_id, name="Moong Dal 1kg", quantity="1 kg", price="140"))
            db.commit()

            sf = get_spending_forecast(1, db)
            assert sf["hasSufficientData"] is True
            assert sf["budget"] == 6000.0
            assert "forecastInterval" in sf
            assert sf["forecastInterval"]["low"] <= sf["projectedSpend"] <= sf["forecastInterval"]["high"]
            assert "Holt" in sf["modelUsed"]

            nf = get_nutrition_forecast(1, db)
            assert nf["hasSufficientData"] is True
            assert nf["personalizedRda"] is True
            assert "weeklyTrend" in nf
            assert "optimalAdditions" in nf
            assert nf["optimalAdditions"]["candidatesEvaluated"] >= 1
            assert "projectedNextWeek" in nf["nutrients"]["protein_g"]

            # Also test DB candidate loader with a real FoodItem row
            from app.database.postgres_client import FoodItem, Nutrition, HealthIndicators
            f_row = FoodItem(food_id=99, canonical_name="Ragi Flour", display_name="Ragi Flour", category="Grains")
            db.add(f_row)
            db.add(Nutrition(food_id=99, calories_kcal=328, protein_g=7.3, fiber_g=11.5, sugar_g=0.6))
            db.add(HealthIndicators(food_id=99, is_processed=False, vegetarian=True, vegan=True))
            db.commit()
            cands = load_db_prescriptive_candidates(db, user_id=1)
            assert any(c["name"] == "Ragi Flour" for c in cands)
        finally:
            db.close()
