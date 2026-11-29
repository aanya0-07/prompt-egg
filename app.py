
"""EcoBill Advanced Edition - Smart Household Energy Management."""

import os

import anthropic
import pandas as pd
import streamlit as st

from advisor import demo_plan, get_plan, make_client
from appliances import (
    CO2_PER_KWH,
    breakdown,
    default_table,
    household_text,
    tariff,
)
from eval_data import HOUSEHOLDS, RUBRIC
from evaluate import load_results, run_evaluation
from prompts import BEST_VERSION, PROMPT_VERSIONS


# ==================================================
# PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="EcoBill Advanced",
    page_icon="⚡",
    layout="wide",
)

st.markdown(
    """
    <style>
    .hero {
        background: linear-gradient(120deg, #0b6e4f, #2fa36b, #f2c14e);
        color: white;
        padding: 28px;
        border-radius: 16px;
        margin-bottom: 20px;
        text-align: center;
    }
    .hero h1 {
        color: white;
        font-size: 40px;
    }
    </style>
    <div class="hero">
        <h1>⚡ EcoBill</h1>
        <p>Smart Electricity Management for Indian Homes</p>
        <p>Save Money | Save Energy | Protect the Environment</p>
    </div>
    """,
    unsafe_allow_html=True,
)


# ==================================================
# API CONFIGURATION
# ==================================================

def _api_key():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]

    try:
        return st.secrets.get("ANTHROPIC_API_KEY")
    except (FileNotFoundError, KeyError):
        return None


client = make_client(_api_key())

BADGE = {
    "Free": ":green-badge[Free]",
    "Low cost": ":blue-badge[Low cost]",
    "Investment": ":orange-badge[Investment]",
}


# ==================================================
# NAVIGATION
# ==================================================

tab_home, tab_results = st.tabs(
    ["🏠 Home Dashboard", "📊 Prompt Evaluation"]
)


# ==================================================
# HOME DASHBOARD
# ==================================================

with tab_home:

    st.header("🏠 Household Electricity Analyzer")

    st.write(
        "Analyze household electricity usage and discover "
        "ways to reduce your monthly bill."
    )

    # ----------------------------------------------
    # BILL DETAILS
    # ----------------------------------------------

    st.subheader("1️⃣ Electricity Bill Details")

    c1, c2 = st.columns(2)

    units = c1.number_input(
        "Monthly electricity consumption (kWh)",
        min_value=0,
        value=250,
        step=10,
    )

    bill = c2.number_input(
        "Monthly electricity bill (₹)",
        min_value=0,
        value=1800,
        step=50,
    )

    c3, c4 = st.columns(2)

    people = c3.number_input(
        "Number of household members",
        min_value=1,
        value=4,
    )

    city = c4.text_input(
        "City",
        placeholder="Example: Bengaluru",
    )

    # ----------------------------------------------
    # APPLIANCE INFORMATION
    # ----------------------------------------------

    st.subheader("2️⃣ Appliance Information")

    st.caption(
        "Edit appliance quantities and usage hours "
        "according to your household."
    )

    table = st.data_editor(
        default_table(),
        hide_index=True,
        width="stretch",
        disabled=["Appliance"],
        column_config={
            "Watts": st.column_config.NumberColumn(
                min_value=0
            ),
            "How many": st.column_config.NumberColumn(
                min_value=0,
                step=1,
            ),
            "Hours per day": st.column_config.NumberColumn(
                min_value=0,
                max_value=24,
                step=0.5,
            ),
        },
        key="appliances",
    )

    # ----------------------------------------------
    # GENERATE SAVING PLAN
    # ----------------------------------------------

    if st.button(
        "💡 Generate My Saving Plan",
        type="primary",
        width="stretch",
    ):

        bd = breakdown(table)

        if bd.empty:
            st.warning("Please add at least one appliance.")

        else:

            with st.spinner("Analyzing your household..."):

                if client:
                    try:
                        plan = get_plan(
                            client,
                            PROMPT_VERSIONS[BEST_VERSION],
                            household_text(
                                units,
                                bill,
                                people,
                                city,
                                bd,
                            ),
                        )

                    except anthropic.APIError:
                        st.warning(
                            "AI unavailable. Using demo recommendations."
                        )
                        plan = demo_plan(bd)

                    except Exception as error:
                        st.warning(
                            f"AI request failed: {error}. "
                            "Using demo recommendations."
                        )
                        plan = demo_plan(bd)

                else:
                    plan = demo_plan(bd)

            st.session_state.result = (
                plan,
                bd,
                tariff(units, bill),
                units,
                people,
                bill,
            )

    # ----------------------------------------------
    # DISPLAY ANALYSIS
    # ----------------------------------------------

    if "result" in st.session_state:

        (
            plan,
            bd,
            price,
            saved_input_units,
            saved_people,
            entered_bill,
        ) = st.session_state.result

        saved_units = sum(
            tip.units_saved_per_month
            for tip in plan.tips
        )

        st.divider()
        st.header("✅ Your Electricity Analysis")

        m1, m2, m3 = st.columns(3)

        m1.metric(
            "💰 Potential Monthly Savings",
            f"₹{saved_units * price:,.0f}",
        )

        m2.metric(
            "⚡ Potential Units Saved",
            f"{saved_units:.1f} kWh",
        )

        m3.metric(
            "🌍 Monthly CO₂ Avoided",
            f"{saved_units * CO2_PER_KWH:.1f} kg",
        )

        st.info(plan.summary)

        if plan.check_note:
            st.warning(plan.check_note)

        # APPLIANCE CHART

        st.subheader("📊 Appliance Consumption Breakdown")

        st.bar_chart(
            bd.set_index("Appliance")["Units per month"],
            horizontal=True,
        )

        # AI RECOMMENDATIONS

        st.subheader("🤖 Personalized Recommendations")

        for i, tip in enumerate(plan.tips, 1):

            with st.container(border=True):

                st.markdown(
                    f"**{i}. {tip.title}** {BADGE[tip.kind]}"
                )

                st.write(tip.how_to)

                cost = (
                    "No cost"
                    if tip.upfront_cost_inr == 0
                    else f"Estimated upfront cost: ₹{tip.upfront_cost_inr:,.0f}"
                )

                st.markdown(
                    f"Potential savings: "
                    f"**{tip.units_saved_per_month:g} kWh/month "
                    f"= ₹{tip.units_saved_per_month * price:,.0f}/month**"
                )

                st.caption(
                    f"{cost} | Calculation: {tip.calculation}"
                )

        # ==========================================
        # FEATURE 1: EFFICIENCY SCORE
        # ==========================================

        st.divider()
        st.header("🚀 Advanced Energy Intelligence")

        st.subheader("🏆 Household Efficiency Score")

        per_person = saved_input_units / saved_people

        efficiency_score = max(
            0,
            min(100, 100 - (per_person / 150 * 100)),
        )

        a, b = st.columns(2)

        a.metric(
            "Efficiency Score",
            f"{efficiency_score:.0f}/100",
        )

        b.metric(
            "Consumption Per Person",
            f"{per_person:.1f} kWh",
        )

        st.progress(efficiency_score / 100)

        st.caption(
            "Custom indicative score for this project, "
            "not an official energy-efficiency rating."
        )

        # ==========================================
        # FEATURE 2: SAVINGS SIMULATOR
        # ==========================================

        st.subheader("⚡ What-if Savings Simulator")

        reduction = st.slider(
            "Target electricity reduction (%)",
            5,
            30,
            10,
            step=5,
            key="savings_slider",
        )

        simulated_units = saved_input_units * reduction / 100
        simulated_money = simulated_units * price

        a, b, c = st.columns(3)

        a.metric("Units Saved", f"{simulated_units:.1f} kWh")
        b.metric("Monthly Savings", f"₹{simulated_money:,.0f}")
        c.metric("Yearly Savings", f"₹{simulated_money * 12:,.0f}")

        # ==========================================
        # FEATURE 3: CSV REPORT
        # ==========================================

        st.subheader("📥 Download Energy Report")

        report = bd.copy()

        report["Estimated Monthly Cost (₹)"] = (
            report["Units per month"] * price
        )

        st.download_button(
            "Download CSV Energy Report",
            data=report.to_csv(
                index=False
            ).encode("utf-8-sig"),
            file_name="EcoBill_Energy_Report.csv",
            mime="text/csv",
        )

        # ==========================================
        # FEATURE 4: USAGE ESTIMATOR
        # ==========================================

        st.divider()
        st.subheader("🔮 Next Month Usage Estimator")

        growth = st.slider(
            "Expected change in electricity usage (%)",
            min_value=-20,
            max_value=30,
            value=0,
            step=5,
            key="growth_slider",
        )

        predicted_units = saved_input_units * (1 + growth / 100)
        predicted_bill = predicted_units * price

        a, b = st.columns(2)

        a.metric(
            "Estimated Next Month Usage",
            f"{predicted_units:.1f} kWh",
        )

        b.metric(
            "Estimated Next Month Bill",
            f"₹{predicted_bill:,.0f}",
        )

        st.caption(
            "Scenario estimate based on the selected usage change; "
            "not a historical machine-learning forecast."
        )

        # ==========================================
        # FEATURE 5: APPLIANCE ANALYZER
        # ==========================================

        st.divider()
        st.subheader("🔍 Appliance Consumption Analyzer")

        ranking = bd.sort_values(
            "Units per month",
            ascending=False,
        ).reset_index(drop=True)

        st.dataframe(
            ranking[["Appliance", "Units per month"]].head(5),
            hide_index=True,
            width="stretch",
        )

        if not ranking.empty:

            top = ranking.iloc[0]

            st.warning(
                f"Highest electricity consumer: {top['Appliance']} "
                f"({top['Units per month']:.1f} kWh/month)."
            )

            st.caption(
                "High consumption does not necessarily mean waste."
            )

        # ==========================================
        # FEATURE 6: BUDGET TRACKER
        # ==========================================

        st.divider()
        st.subheader("💰 Monthly Electricity Budget Tracker")

        budget = st.number_input(
            "Set your monthly electricity budget (₹)",
            min_value=100,
            value=2500,
            step=100,
            key="budget_input",
        )

        estimated_bill = saved_input_units * price
        remaining = budget - estimated_bill

        a, b = st.columns(2)

        a.metric("Estimated Bill", f"₹{estimated_bill:,.0f}")
        b.metric("Budget Remaining", f"₹{remaining:,.0f}")

        st.progress(
            min(1.0, max(0.0, estimated_bill / budget))
        )

        if remaining < 0:
            st.error(f"Budget exceeded by ₹{abs(remaining):,.0f}.")

        else:
            st.success(f"You have ₹{remaining:,.0f} remaining.")

        # ==========================================
        # FEATURE 7: CARBON CALCULATOR
        # ==========================================

        st.divider()
        st.subheader("🌍 Carbon Footprint Calculator")

        monthly_carbon = saved_input_units * CO2_PER_KWH
        yearly_carbon = monthly_carbon * 12

        a, b = st.columns(2)

        a.metric("Monthly CO₂ Emissions", f"{monthly_carbon:.1f} kg")
        b.metric("Yearly CO₂ Emissions", f"{yearly_carbon:.1f} kg")

        st.info(
            f"Estimated yearly emissions: "
            f"{yearly_carbon / 1000:.2f} tonnes of CO₂."
        )

        # ==========================================
        # FEATURE 8: STATISTICAL ANOMALY DETECTION
        # ==========================================

        st.divider()
        st.subheader("🧠 Smart Appliance Anomaly Detection")

        st.write(
            "This module uses the Interquartile Range (IQR) "
            "statistical method to flag unusually high appliance "
            "consumption compared with the household's other appliances."
        )

        anomaly_data = bd.copy()

        anomaly_data["Units per month"] = pd.to_numeric(
            anomaly_data["Units per month"],
            errors="coerce",
        )

        anomaly_data = anomaly_data.dropna(
            subset=["Units per month"]
        )

        anomaly_data = anomaly_data[
            anomaly_data["Units per month"] >= 0
        ]

        values = anomaly_data["Units per month"]

        if len(values) >= 4 and values.nunique() > 1:

            q1 = values.quantile(0.25)
            q3 = values.quantile(0.75)
            iqr = q3 - q1

            upper_limit = q3 + (1.5 * iqr)

            anomaly_data["Status"] = anomaly_data[
                "Units per month"
            ].apply(
                lambda value: (
                    "⚠️ Unusually high"
                    if value > upper_limit
                    else "Normal range"
                )
            )

            st.metric(
                "Statistical Upper Threshold",
                f"{upper_limit:.1f} kWh/month",
            )

            st.dataframe(
                anomaly_data[
                    ["Appliance", "Units per month", "Status"]
                ],
                hide_index=True,
                width="stretch",
            )

            flagged = anomaly_data[
                anomaly_data["Units per month"] > upper_limit
            ]

            if not flagged.empty:

                st.warning(
                    "Potential high-consumption anomalies detected: "
                    + ", ".join(flagged["Appliance"].astype(str))
                )

                st.write(
                    "Investigate operating hours, standby usage, "
                    "appliance condition and actual power ratings."
                )

            else:

                st.success(
                    "No unusually high consumption values were "
                    "detected using the IQR threshold."
                )

        else:

            st.info(
                "Add at least four appliances with varying "
                "consumption values to perform IQR anomaly detection."
            )

        st.caption(
            "This is a statistical screening tool, not proof of an "
            "electrical fault or wasted electricity. The result depends "
            "on the appliances entered."
        )

        # ==========================================
        # FEATURE 9: APPLIANCE REPLACEMENT SIMULATOR
        # ==========================================

        st.divider()
        st.subheader("🔄 Smart Appliance Replacement Simulator")

        st.write(
            "Compare an existing appliance with a more efficient "
            "replacement to estimate the financial benefit."
        )

        r1, r2 = st.columns(2)

        old_watts = r1.number_input(
            "Current appliance power (Watts)",
            min_value=1,
            value=2000,
            step=100,
            key="old_watts",
        )

        new_watts = r2.number_input(
            "Replacement appliance power (Watts)",
            min_value=1,
            value=1200,
            step=100,
            key="new_watts",
        )

        r3, r4 = st.columns(2)

        daily_hours = r3.number_input(
            "Daily usage hours",
            min_value=0.0,
            max_value=24.0,
            value=5.0,
            step=0.5,
            key="replacement_hours",
        )

        quantity = r4.number_input(
            "Number of appliances",
            min_value=1,
            value=1,
            step=1,
            key="replacement_quantity",
        )

        old_monthly_units = (
            old_watts * daily_hours * 30 * quantity / 1000
        )

        new_monthly_units = (
            new_watts * daily_hours * 30 * quantity / 1000
        )

        monthly_unit_saving = max(
            0,
            old_monthly_units - new_monthly_units,
        )

        monthly_money_saving = monthly_unit_saving * price
        yearly_money_saving = monthly_money_saving * 12

        replacement_cost = st.number_input(
            "Estimated replacement purchase cost (₹)",
            min_value=0,
            value=15000,
            step=500,
            key="replacement_cost",
        )

        if new_watts < old_watts:

            s1, s2, s3 = st.columns(3)

            s1.metric(
                "Monthly Units Saved",
                f"{monthly_unit_saving:.1f} kWh",
            )

            s2.metric(
                "Monthly Money Saved",
                f"₹{monthly_money_saving:,.0f}",
            )

            s3.metric(
                "Yearly Money Saved",
                f"₹{yearly_money_saving:,.0f}",
            )

            if monthly_money_saving > 0:

                payback = replacement_cost / monthly_money_saving

                st.metric(
                    "Estimated Payback Period",
                    f"{payback:.1f} months",
                )

                st.caption(
                    "Payback period = replacement cost divided by "
                    "estimated monthly bill savings."
                )

            else:

                st.info(
                    "No financial payback can be calculated "
                    "because estimated monthly savings are zero."
                )

        elif new_watts == old_watts:

            st.info(
                "Both appliances have the same power rating. "
                "There are no estimated electricity savings."
            )

        else:

            st.warning(
                "The replacement appliance uses more power. "
                "It may increase your electricity bill."
            )

        st.caption(
            "Assumes both appliances operate for the same hours, "
            "for 30 days per month. Actual savings depend on "
            "real-world performance and tariff slabs."
        )

        # ==========================================
        # FEATURE 10: OPTIMIZED RECOMMENDATION RANKING
        # ==========================================

        st.divider()
        st.subheader("🎯 Smart Recommendation Optimization")

        st.write(
            "Rank the AI recommendations by estimated monthly "
            "financial savings and payback period."
        )

        recommendation_rows = []

        for tip in plan.tips:

            monthly_saving = (
                float(tip.units_saved_per_month) * price
            )

            upfront_cost = float(tip.upfront_cost_inr)

            if monthly_saving > 0:
                payback_months = upfront_cost / monthly_saving
            else:
                payback_months = None

            recommendation_rows.append(
                {
                    "Action": tip.title,
                    "Monthly Savings (₹)": monthly_saving,
                    "Upfront Cost (₹)": upfront_cost,
                    "Payback (months)": payback_months,
                    "Annual Savings (₹)": monthly_saving * 12,
                }
            )

        if recommendation_rows:

            recommendation_df = pd.DataFrame(
                recommendation_rows
            )

            recommendation_df = recommendation_df.sort_values(
                by=[
                    "Payback (months)",
                    "Monthly Savings (₹)",
                ],
                ascending=[True, False],
                na_position="last",
            )

            st.dataframe(
                recommendation_df.round(2),
                hide_index=True,
                width="stretch",
            )

            best_action = recommendation_df.iloc[0]

            st.success(
                f"Recommended first action: {best_action['Action']}"
            )

            st.caption(
                "Ranking prioritizes shorter calculated payback periods. "
                "It is an estimate, not a guarantee of actual savings."
            )

        else:

            st.info(
                "No recommendations are available to rank."
            )

    else:

        st.info(
            "Enter your electricity details and click "
            "Generate My Saving Plan to begin."
        )

    if not client:

        st.caption(
            "Demo mode: Recommendations use built-in rules. "
            "Connect an API key to use AI-generated plans."
        )


# ==================================================
# PROMPT ENGINEERING EVALUATION
# ==================================================

with tab_results:

    st.header("📊 Prompt Engineering Evaluation")

    st.write(
        f"We developed {len(PROMPT_VERSIONS)} prompt versions "
        f"and tested them using {len(HOUSEHOLDS)} sample households."
    )

    st.write(
        "Evaluation criteria include accuracy, personalization, "
        "simplicity, affordability and sustainability."
    )

    df = load_results()

    if df is None:

        st.info("No evaluation results available yet.")

        if client:

            if st.button("▶️ Run Prompt Evaluation"):

                bar = st.progress(0.0)

                run_evaluation(
                    client,
                    progress=lambda i, n: bar.progress(i / n),
                )

                st.success("Evaluation completed!")

                st.rerun()

        else:

            st.warning(
                "An Anthropic API key is required "
                "to run AI prompt evaluation."
            )

    else:

        criteria = list(RUBRIC)

        summary = (
            df.groupby("version")[criteria + ["total"]]
            .mean()
            .reindex(list(PROMPT_VERSIONS))
            .round(1)
        )

        best = summary["total"].idxmax()

        st.success(
            f"🏆 Best Prompt: {best} - "
            f"{summary.loc[best, 'total']} / {5 * len(criteria)}"
        )

        st.subheader("Prompt Performance Comparison")

        st.bar_chart(
            summary["total"],
            horizontal=True,
        )

        with st.expander("View Evaluation Scores"):

            st.dataframe(
                summary,
                width="stretch",
            )

    with st.expander("🧠 View All Prompt Versions"):

        for version, prompt in PROMPT_VERSIONS.items():

            st.markdown(f"### {version}")

            st.code(
                prompt or "(No instructions)",
                language="markdown",
            )


# ==================================================
# FOOTER
# ==================================================

st.divider()

st.caption(
    "⚡ EcoBill Advanced | AI + Statistical Analysis + "
    "Energy Optimization | Save Energy, Save Money."
)
