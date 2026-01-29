import numpy as np
import plotnine as p9
import polars as pl
import streamlit as st

# --- Streamlit Page Config ---
st.set_page_config(page_title="529 vs Taxable Optimizer", layout="wide")

st.title("🎓 529 Plan vs. Taxable Brokerage Optimizer")
st.markdown("""
This app calculates the 'Regret' of over or under-funding a 529 account based on 
projected college costs and California's specific tax non-conformity.
""")

# --- Sidebar: Constants & Parameters ---
st.sidebar.header("Economic & Tax Assumptions")

YEARS = st.sidebar.slider("Investment Horizon (Years)", 1, 30, 14)
GROWTH_RATE = st.sidebar.slider(
    "Annual Growth Rate (Capital Appreciation)", 0.0, 0.10, 0.05, step=0.01
)
DIV_YIELD = st.sidebar.slider("Annual Dividend Yield", 0.0, 0.10, 0.02, step=0.005)

st.sidebar.subheader("Tax Rates")
FED_ORD_TAX = st.sidebar.slider("Federal Ordinary Tax", 0.0, 0.37, 0.24)
CA_ORD_TAX = st.sidebar.slider(
    "CA Ordinary Tax (incl. Mental Health)",
    0.0,
    0.133,
    0.093,
    step=0.001,
    format="%0.3f",
)
FED_LTCG_TAX = st.sidebar.slider(
    "Federal LTCG (incl. NIIT)", 0.0, 0.238, 0.15, step=0.001, format="%0.3f"
)
CA_LTCG_TAX = CA_ORD_TAX  # CA taxes gains as ordinary income

st.sidebar.subheader("Limits & Penalties")
ROTH_CAP = st.sidebar.number_input("Lifetime 529-to-Roth Cap", 0, 100000, 35000)
FOREIGN_TAX_FUDGE = 0.02

# Derived Rates
TAX_DIVIDENDS = FED_LTCG_TAX + CA_LTCG_TAX - FOREIGN_TAX_FUDGE
TAX_LTCG = FED_LTCG_TAX + CA_LTCG_TAX
TAX_529_PENALTY = (FED_ORD_TAX + 0.10) + (CA_ORD_TAX + 0.025)
TAX_529_ROTH_CA = CA_ORD_TAX + 0.025


# --- Simulation Logic ---
def simulate_529(principal, college_cost):
    total_val = principal * (1 + GROWTH_RATE + DIV_YIELD) ** YEARS
    total_growth = total_val - principal
    growth_ratio = total_growth / total_val if total_val > 0 else 0

    qual_spend = min(total_val, college_cost)
    remaining = total_val - qual_spend

    roth_amt = min(remaining, ROTH_CAP)
    roth_growth = roth_amt * growth_ratio
    net_roth = roth_amt - (roth_growth * TAX_529_ROTH_CA)

    cash_left = max(0.0, remaining - roth_amt)
    cash_growth = cash_left * growth_ratio
    net_cash = cash_left - (cash_growth * TAX_529_PENALTY)

    return qual_spend + net_roth + net_cash


def simulate_taxable(principal):
    effective_rate = GROWTH_RATE + DIV_YIELD * (1 - TAX_DIVIDENDS)
    total_val = principal * (1 + effective_rate) ** YEARS

    total_return_dollars = total_val - principal
    reinvested_divs = (
        total_return_dollars * (DIV_YIELD * (1 - TAX_DIVIDENDS) / effective_rate)
        if effective_rate > 0
        else 0
    )
    basis = principal + reinvested_divs

    gains = max(0.0, total_val - basis)
    return total_val - (gains * TAX_LTCG)


# --- Data Processing ---
college_cost_options = [0, 100000, 200000, 300000, 400000, 500000, 600000]
initial_investments = np.linspace(0, 500000, 200)

data = []
for principal in initial_investments:
    for cost in college_cost_options:
        val_529 = simulate_529(principal, cost)
        val_taxable = simulate_taxable(principal)
        data.append(
            {
                "Initial Investment": principal,
                "College Cost": f"${cost / 1000:.0f}k",
                "Advantage": val_529 - val_taxable,
            }
        )

df = pl.DataFrame(data)

# Calculate Regret
optimal_df = df.group_by("College Cost").agg(pl.col("Advantage").max().alias("MaxAdv"))
regret_df = df.join(optimal_df, on="College Cost").with_columns(
    Regret=pl.col("MaxAdv") - pl.col("Advantage")
)

# --- Plotting ---
plot = (
    p9.ggplot(
        regret_df.filter(pl.col("Initial Investment") <= 300000),
        p9.aes(x="Initial Investment", y="Regret", color="College Cost"),
    )
    + p9.geom_hline(yintercept=0, color="black")
    + p9.geom_line(size=1.5)
    + p9.labs(
        title="Regret vs. 529 Investment Level",
        x="Initial 529 Investment ($)",
        y="Regret ($)",
    )
    + p9.scale_x_continuous(labels=lambda ticks: [f"${x:,.0f}" for x in ticks])
    + p9.scale_y_continuous(labels=lambda ticks: [f"${x:,.0f}" for x in ticks])
    + p9.theme_minimal()
)

# Display in Streamlit
st.pyplot(p9.ggplot.draw(plot))

st.info(
    "💡 **Regret** is defined here as the difference between your outcome and the outcome of the 'perfect' initial investment for that specific college cost."
)
