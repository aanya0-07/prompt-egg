"""EcoBill – electricity bill saver for Indian homes.   Run:  streamlit run app.py"""
from __future__ import annotations

import os

import anthropic
import streamlit as st

from advisor import demo_plan, get_plan, make_client
from appliances import CO2_PER_KWH, breakdown, default_table, household_text, tariff
from eval_data import HOUSEHOLDS, RUBRIC
from evaluate import load_results, run_evaluation
from prompts import BEST_VERSION, PROMPT_VERSIONS
from real_check import run as run_real_check

st.set_page_config(page_title="EcoBill – Save Electricity", page_icon="⚡", layout="centered")

st.markdown(
    """
    <style>
      [data-testid="stSidebar"], [data-testid="collapsedControl"] {display:none;}
      .hero {background: linear-gradient(120deg,#0b6e4f,#2fa36b 60%,#f2c14e); color:#fff;
             padding:1.3rem 1.5rem; border-radius:16px; margin-bottom:1rem; text-align:center;}
      .hero h1 {margin:0; font-size:2rem; color:#fff;}
      .hero p {margin:.35rem 0 0; font-size:1.05rem; opacity:.95;}
    </style>
    <div class="hero">
      <h1>⚡ EcoBill</h1>
      <p>Enter your electricity bill and get a simple plan to save money and cut pollution</p>
    </div>
    """,
    unsafe_allow_html=True,
)


def _api_key() -> str | None:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        return st.secrets.get("ANTHROPIC_API_KEY")
    except FileNotFoundError:
        return None


client = make_client(_api_key())
BADGE = {"Free": ":green-badge[Free]", "Low cost": ":blue-badge[Low cost]", "Investment": ":orange-badge[Investment]"}

tab_home, tab_results = st.tabs(["🏠 Check my home", "📊 Project results"])

# ---------------------------------------------------------------- main tool
with tab_home:
    st.subheader("1️⃣ Your bill")
    c1, c2 = st.columns(2)
    units = c1.number_input("Units used this month (kWh)", min_value=0, value=250, step=10,
                            help="Printed on your bill as 'units consumed'")
    bill = c2.number_input("Bill amount (₹)", min_value=0, value=1800, step=50)
    c3, c4 = st.columns(2)
    people = c3.number_input("People at home", min_value=1, value=4)
    city = c4.text_input("City (optional)", placeholder="e.g. Delhi")

    st.subheader("2️⃣ Your appliances")
    st.caption("Change the numbers to match your home. Put 0 in 'How many' if you don't have it.")
    table = st.data_editor(
        default_table(),
        hide_index=True,
        width="stretch",
        disabled=["Appliance"],
        column_config={
            "Watts": st.column_config.NumberColumn(min_value=0, help="Power rating (leave as is if unsure)"),
            "How many": st.column_config.NumberColumn(min_value=0, step=1),
            "Hours per day": st.column_config.NumberColumn(min_value=0.0, max_value=24.0, step=0.5),
        },
        key="appliances",
    )

    if st.button("💡 Get my saving plan", type="primary", width="stretch"):
        bd = breakdown(table)
        if bd.empty:
            st.warning("Please add at least one appliance.")
        else:
            with st.spinner("Making your plan…"):
                if client:
                    try:
                        plan = get_plan(client, PROMPT_VERSIONS[BEST_VERSION],
                                        household_text(units, bill, people, city, bd))
                    except (anthropic.APIError, RuntimeError):
                        st.error("Sorry, something went wrong. Showing a basic plan instead.")
                        plan = demo_plan(bd)
                else:
                    plan = demo_plan(bd)
            st.session_state.result = (plan, bd, tariff(units, bill))

    if "result" in st.session_state:
        plan, bd, price = st.session_state.result
        saved_units = sum(t.units_saved_per_month for t in plan.tips)
        st.divider()
        st.subheader("✅ Your saving plan")
        m1, m2, m3 = st.columns(3)
        m1.metric("💰 Money saved", f"₹{saved_units * price:,.0f}/month")
        m2.metric("⚡ Units saved", f"{saved_units:,.0f}/month")
        m3.metric("🌍 CO₂ avoided", f"{saved_units * CO2_PER_KWH:,.0f} kg/month")
        st.caption(f"That's about ₹{saved_units * price * 12:,.0f} and "
                   f"{saved_units * CO2_PER_KWH * 12:,.0f} kg CO₂ in a year (estimates).")

        st.info(plan.summary)
        if plan.check_note:
            st.warning(plan.check_note)

        st.markdown("**Where your electricity goes**")
        st.bar_chart(bd.set_index("Appliance")["Units per month"], horizontal=True, color="#2fa36b")

        st.markdown("**What you can do**")
        for i, t in enumerate(plan.tips, 1):
            with st.container(border=True):
                st.markdown(f"**{i}. {t.title}** &nbsp; {BADGE[t.kind]}")
                st.write(t.how_to)
                cost = "No cost" if t.upfront_cost_inr == 0 else f"Costs about ₹{t.upfront_cost_inr:,}"
                st.markdown(f"Saves about **{t.units_saved_per_month:g} units = ₹{t.units_saved_per_month * price:,.0f} a month** · {cost}")
                st.caption(f"How we worked it out: {t.calculation}")

    if not client:
        st.caption("Demo version – tips come from simple built-in rules.")

# ---------------------------------------------------------------- project results
with tab_results:
    st.markdown(
        f"We wrote **{len(PROMPT_VERSIONS)} versions** of the AI prompt, tested each on "
        f"**{len(HOUSEHOLDS)} example households**, and scored every plan out of 5 on: "
        "accuracy, personalisation, simplicity, affordability and sustainability."
    )

    df = load_results()
    if df is None:
        st.info("No test results yet.")
        if client and st.button("▶️ Run the test"):
            bar = st.progress(0.0)
            run_evaluation(client, progress=lambda i, n: bar.progress(i / n))
            st.rerun()
    else:
        crit = list(RUBRIC)
        summary = df.groupby("version")[crit + ["total"]].mean().reindex(list(PROMPT_VERSIONS)).round(1)
        best = summary["total"].idxmax()
        st.success(f"Best prompt: **{best}** – {summary.loc[best, 'total']} / {5 * len(crit)}")
        st.bar_chart(summary["total"], horizontal=True, color="#0b6e4f")
        with st.expander("Scores by criterion"):
            st.dataframe(summary, width="stretch")

    st.divider()
    st.subheader("🔬 Tested on real data")
    try:
        real = run_real_check()
    except FileNotFoundError:
        st.info("No real data yet. Run `python real_data/build_all.py` to download it.")
    else:
        a, w, homes = real["appliances"], real["wattage"], real["homes"]
        st.markdown(
            f"We ran EcoBill on **{len(homes)} real homes** with whole-home meters "
            f"({', '.join(homes['dataset'].unique())}) and compared it with **{len(w)} appliance measurements** "
            f"from {w['dataset'].nunique()} datasets ({', '.join(w['dataset'].unique())})."
        )
        r1, r2, r3 = st.columns(3)
        r1.metric("Wattages within 25%", f"{w['within_25pct'].sum()} / {len(w)}",
                  help="EcoBill's assumed watts vs watts measured in real homes")
        total_err = (a["ecobill_units"].sum() - a["metered_units"].sum()) / a["metered_units"].sum()
        r2.metric("Monthly units accuracy", f"{1 - abs(total_err):.1%}",
                  help="EcoBill's estimate vs the meters, all metered appliances together")
        checks = real["checks"]
        r3.metric("Plan checks passed", f"{checks['passed'].mean():.0%}", help="Demo-mode saving plans on the real homes")
        st.markdown("**Accuracy on real data**")
        st.dataframe(real["accuracy"].rename(columns=str.capitalize), hide_index=True, width="stretch")
        st.markdown("**Wattage: EcoBill vs measured**")
        st.dataframe(
            w.drop(columns="home_id").rename(columns={
                "dataset": "Dataset", "appliance": "Appliance", "source": "Measured by", "assumed_watts": "EcoBill watts",
                "tests": "Tests", "measured_watts": "Measured watts", "error_pct": "Error %", "within_25pct": "Within 25%"}),
            hide_index=True, width="stretch",
        )
        st.markdown("**Monthly units: EcoBill vs meters**")
        st.dataframe(
            a.drop(columns="home_id").rename(columns={
                "dataset": "Dataset", "appliance": "Appliance", "assumed_watts": "EcoBill watts",
                "measured_watts": "Measured watts", "hours_per_day": "Hours/day", "ecobill_units": "EcoBill units",
                "metered_units": "Metered units", "error_pct": "Error %", "within_25pct": "Within 25%"}),
            hide_index=True, width="stretch",
        )
        st.markdown("**Real bills vs the appliances EcoBill was given**")
        st.dataframe(
            homes.drop(columns="source").rename(columns={
                "dataset": "Dataset", "home_id": "Home", "days_observed": "Days metered", "metered_units": "Real units/month",
                "ecobill_estimate": "EcoBill estimate", "gap_pct": "Gap %", "should_flag": "Should warn"}),
            hide_index=True, width="stretch",
        )
        st.markdown("**Saving plan checks on the real homes**")
        st.dataframe(
            checks.assign(Result=checks["passed"].map({True: "✅ Pass", False: "❌ Fail"}))
            [["home_id", "plan", "check", "Result", "detail"]].rename(
                columns={"home_id": "Home", "plan": "Plan", "check": "Check", "detail": "Detail"}),
            hide_index=True, width="stretch",
        )
        st.caption("Sources: " + " · ".join(homes["source"].unique()) + " · Dinar et al., Sensors 2025, 25, 4601. "
                   "Run `python real_check.py --ai` to test Claude's plans as well.")

    with st.expander("See the prompts"):
        for v, p in PROMPT_VERSIONS.items():
            st.markdown(f"**{v}**")
            st.code(p or "(no instructions)", language="markdown")
