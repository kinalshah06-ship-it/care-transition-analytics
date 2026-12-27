import pandas as pd
import streamlit as st

st.title("Care Transition Efficiency & Placement Outcome Analytics")

data = pd.read_csv("data/care_transitions_clean.csv", parse_dates=["date"])
first_date = data["date"].min().date()
last_date = data["date"].max().date()

selected_dates = st.sidebar.date_input(
    "Reporting date range",
    value=(first_date, last_date),
    min_value=first_date,
    max_value=last_date,
)

if len(selected_dates) < 2:
    st.info("Choose both a start date and an end date.")
    st.stop()

start_date, end_date = selected_dates
in_range = data["date"].between(pd.Timestamp(start_date), pd.Timestamp(end_date))
data = data.loc[in_range].copy()

if data.empty:
    st.info("There are no reported dates in this range. Choose another range.")
    st.stop()

def percent_text(numerator, denominator):
    if denominator <= 0:
        return "N/A"
    percentage = numerator / denominator * 100
    return f"{percentage:.2f}%"

total_entries = data["cbp_entries"].sum()
total_transfers = data["cbp_transfers"].sum()

daily_discharges = data["hhs_discharges"]
total_discharges = daily_discharges.sum()

transfer_ratio = percent_text(total_transfers, data["cbp_custody"].sum())
discharge_index = percent_text(total_discharges, data["hhs_care"].sum())
throughput = percent_text(total_discharges, total_entries)

daily_gap = data["cbp_transfers"] - daily_discharges
backlog_rate = daily_gap.mean()

stability = "N/A"
if daily_discharges.count() >= 2:
    discharge_std = daily_discharges.std(ddof=0)
    stability = percent_text(discharge_std, daily_discharges.mean())

st.subheader("Key performance indicators")
st.caption(f"Based on {len(data):,} reporting dates in the selected range.")

transfer_card, discharge_card, throughput_card = st.columns(3)
transfer_card.metric("Transfer efficiency ratio", transfer_ratio)
discharge_card.metric("Discharge effectiveness index", discharge_index)
throughput_card.metric("Pipeline throughput", throughput)

backlog_card, stability_card = st.columns(2)
backlog_card.metric("Backlog accumulation rate", f"{backlog_rate:+.2f} / day")
stability_card.metric("Outcome stability score", stability)

st.subheader("Care pipeline flows")

pipeline = pd.DataFrame({
    "stage": ["CBP entries", "CBP transfers", "HHS discharges"],
    "reported_count": [total_entries, total_transfers, total_discharges],
})

st.bar_chart(pipeline, x="stage", y="reported_count")
st.caption("Totals use the selected reporting dates. Children discharged during this period may have entered care earlier.")

st.subheader("Transfer and discharge efficiency")

view = st.sidebar.radio("Transfer and discharge view", ["Counts", "Ratios"])

efficiency = data[["date", "cbp_transfers", "hhs_discharges"]].copy()

if view == "Ratios":
    cbp_custody = data["cbp_custody"].where(data["cbp_custody"] > 0)
    hhs_care = data["hhs_care"].where(data["hhs_care"] > 0)

    efficiency["Transfer efficiency (%)"] = data["cbp_transfers"] / cbp_custody * 100
    efficiency["Discharge effectiveness (%)"] = data["hhs_discharges"] / hhs_care * 100
    transfer_column = "Transfer efficiency (%)"
    discharge_column = "Discharge effectiveness (%)"
else:
    transfer_column = "cbp_transfers"
    discharge_column = "hhs_discharges"

st.markdown("**Daily CBP transfers**")
st.line_chart(efficiency, x="date", y=transfer_column)

st.markdown("**Daily HHS discharges**")
st.line_chart(efficiency, x="date", y=discharge_column)


data["month"] = data["date"].dt.strftime("%Y-%m")

monthly = data.groupby("month", as_index=False).agg(
    average_discharges=("hhs_discharges", "mean"),
)

st.subheader("Average HHS discharges per reported day")
st.bar_chart(monthly, x="month", y="average_discharges")
st.caption("Each point averages the reported dates within the selected range. A selection may cover only part of a month.")

st.subheader("Bottleneck indicators")

data = data.sort_values("date")
data["cbp_flow_gap"] = data["cbp_entries"] - data["cbp_transfers"]
data["hhs_flow_gap"] = data["cbp_transfers"] - data["hhs_discharges"]

monthly_bottlenecks = data.groupby("month", as_index=False).agg(
    cbp_average_gap=("cbp_flow_gap", "mean"),
    hhs_average_gap=("hhs_flow_gap", "mean"),
    cbp_first=("cbp_custody", "first"),
    cbp_last=("cbp_custody", "last"),
    hhs_first=("hhs_care", "first"),
    hhs_last=("hhs_care", "last"),
)

monthly_bottlenecks["cbp_custody_change"] = (
    monthly_bottlenecks["cbp_last"] - monthly_bottlenecks["cbp_first"]
)
monthly_bottlenecks["hhs_caseload_change"] = (
    monthly_bottlenecks["hhs_last"] - monthly_bottlenecks["hhs_first"]
)

st.markdown("**Average flow gap by month**")
st.bar_chart(
    monthly_bottlenecks,
    x="month",
    y=["cbp_average_gap", "hhs_average_gap"],
    y_label="Children per reported day",
    stack=False,
)

st.markdown("**Caseload change by month**")
st.bar_chart(
    monthly_bottlenecks,
    x="month",
    y=["cbp_custody_change", "hhs_caseload_change"],
    y_label="Change in reported children",
    stack=False,
)

st.caption(
    "Caseload change compares the first and last reported snapshots "
    "within each month and the selected date range."
)

discharges_by_month = data.groupby("month")["hhs_discharges"]

monthly_stability = discharges_by_month.agg(
    reported_days="count",
    average_discharges="mean",
)
monthly_stability["discharge_std"] = discharges_by_month.std(ddof=0)

average = monthly_stability["average_discharges"]
enough_days = monthly_stability["reported_days"] >= 2
valid_average = average.where((average > 0) & enough_days)

monthly_stability["stability_pct"] = (
    monthly_stability["discharge_std"] / valid_average * 100
)
monthly_stability = monthly_stability.reset_index()


st.subheader("Monthly outcome stability")

if monthly_stability["stability_pct"].notna().any():
    st.bar_chart(
        monthly_stability,
        x="month",
        y="stability_pct",
        y_label="Discharge variability (%)",
    )
else:
    st.info("No month in this selection has enough data to calculate stability.")

st.caption(
    "Lower values mean steadier reported discharge counts relative to the monthly average. "
    "A month needs at least two reported days and a positive average."
)


st.subheader("HHS flow gap alert")

threshold = st.sidebar.number_input(
    "HHS alert threshold (children per reported day)",
    min_value=0.0,
    value=10.0,
    step=1.0,
)

above_threshold = monthly_bottlenecks["hhs_average_gap"] > threshold
caseload_rising = monthly_bottlenecks["hhs_caseload_change"] > 0
flagged_months = monthly_bottlenecks[above_threshold & caseload_rising]

if flagged_months.empty:
    st.info("No selected months met both HHS alert conditions.")
else:
    st.warning(f"{len(flagged_months)} selected month(s) met both HHS alert conditions.")
    st.dataframe(
        flagged_months[["month", "hhs_average_gap", "hhs_caseload_change"]].round(2),
        hide_index=True,
    )