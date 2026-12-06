from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from baseline import nearest_feasible_baseline
from generate_data import generate
from model import solve_network

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

st.set_page_config(page_title="McDonald's China SCND Prototype", layout="wide")

@st.cache_data
def load_data():
    if not (DATA / "cities.csv").exists():
        generate(out_dir=DATA)
    return (
        pd.read_csv(DATA / "factories.csv"),
        pd.read_csv(DATA / "dcs.csv"),
        pd.read_csv(DATA / "cities.csv"),
    )

factories, dcs, cities = load_data()

st.title("McDonald's China - Supply Chain Network Design Prototype")
st.caption(
    "Classroom-scale mixed-integer prototype inspired by Tang et al. (2025). "
    "All locations, demands and costs in this app are synthetic; seed = 42."
)

with st.sidebar:
    st.header("Manager controls")
    demand_growth = st.slider("Demand growth", -10, 40, 0, 5) / 100
    transport_mult = st.slider("Transportation cost multiplier", 0.75, 1.50, 1.00, 0.05)
    capacity_mult = st.slider("DC / factory capacity multiplier", 0.80, 1.40, 1.00, 0.05)
    forced_open = st.multiselect("Force DC open", dcs["dc"].tolist())
    forced_closed = st.multiselect(
        "Force DC closed",
        [x for x in dcs["dc"].tolist() if x not in forced_open],
    )
    run = st.button("Run optimization", type="primary")

if "run_once" not in st.session_state:
    st.session_state.run_once = True

if run or st.session_state.run_once:
    st.session_state.run_once = False
    dm = 1 + demand_growth
    baseline = nearest_feasible_baseline(
        factories, dcs, cities,
        demand_multiplier=dm,
        transport_multiplier=transport_mult,
        capacity_multiplier=capacity_mult,
    )
    result = solve_network(
        factories, dcs, cities,
        demand_multiplier=dm,
        transport_multiplier=transport_mult,
        capacity_multiplier=capacity_mult,
        force_open=forced_open,
        force_closed=forced_closed,
    )

    if not result.success:
        st.error(result.status)
        st.stop()

    savings = baseline.total_cost - result.total_cost if baseline.success else float("nan")
    savings_pct = 100 * savings / baseline.total_cost if baseline.success else float("nan")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Optimized annual cost", f"${result.total_cost/1e6:,.2f}M",
              f"{savings_pct:,.1f}% vs baseline" if baseline.success else None)
    c2.metric("Open DCs", f"{len(result.open_dcs)}")
    c3.metric("Avg delivery distance", f"{result.avg_delivery_km:,.0f} km")
    c4.metric("Cities > 300 km", f"{result.long_distance_cities} / {len(cities)}")
    c5.metric("Avg open-DC utilization", f"{100*result.avg_dc_utilization:,.1f}%")

    st.subheader("Baseline vs optimized")
    comparison = pd.DataFrame({
        "Metric": ["Total cost ($M)", "Open DCs", "Avg delivery km", "Cities >300 km", "Avg DC utilization (%)"],
        "Nearest-feasible baseline": [
            baseline.total_cost/1e6 if baseline.success else None,
            len(baseline.open_dcs) if baseline.success else None,
            baseline.avg_delivery_km if baseline.success else None,
            baseline.long_distance_cities if baseline.success else None,
            100*baseline.avg_dc_utilization if baseline.success else None,
        ],
        "Optimized MIP": [
            result.total_cost/1e6, len(result.open_dcs), result.avg_delivery_km,
            result.long_distance_cities, 100*result.avg_dc_utilization,
        ],
    })
    st.dataframe(comparison, use_container_width=True, hide_index=True)

    st.subheader("Network map")
    fig = go.Figure()
    fig.add_trace(go.Scattergeo(
        lon=cities["lon"], lat=cities["lat"], mode="markers", name="Cities",
        marker=dict(size=5, opacity=0.55),
        text=[f"{r.city}<br>Demand: {r.demand:,.0f}" for r in cities.itertuples()],
    ))
    fig.add_trace(go.Scattergeo(
        lon=dcs["lon"], lat=dcs["lat"], mode="markers", name="Candidate DCs",
        marker=dict(size=7, symbol="square", opacity=0.35),
        text=dcs["dc"],
    ))
    fig.add_trace(go.Scattergeo(
        lon=result.open_dcs["lon"], lat=result.open_dcs["lat"], mode="markers", name="Open DCs",
        marker=dict(size=13, symbol="square"),
        text=[f"{r.dc}<br>Utilization: {100*r.utilization:.1f}%" for r in result.open_dcs.itertuples()],
    ))
    fig.add_trace(go.Scattergeo(
        lon=factories["lon"], lat=factories["lat"], mode="markers", name="Factories",
        marker=dict(size=12, symbol="diamond"), text=factories["factory"],
    ))
    fig.update_geos(
        scope="asia", projection_type="natural earth", showland=True,
        lataxis_range=[17, 50], lonaxis_range=[78, 135],
    )
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0), legend_orientation="h")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Cost breakdown")
    cost_df = pd.DataFrame({
        "Component": ["Fixed DC", "Inbound transport", "Outbound transport", "Handling"],
        "Cost": [result.fixed_cost, result.inbound_cost, result.outbound_cost, result.handling_cost],
    })
    st.plotly_chart(px.bar(cost_df, x="Component", y="Cost", text_auto=".2s"), use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Open DCs")
        show = result.open_dcs[["dc", "region", "capacity", "assigned_demand", "utilization"]].copy()
        show["utilization"] = (100 * show["utilization"]).round(1)
        st.dataframe(show, use_container_width=True, hide_index=True)
    with right:
        st.subheader("Longest city deliveries")
        show = result.assignments.nlargest(10, "delivery_km")[["city", "region", "assigned_dc", "delivery_km", "adjusted_demand"]]
        st.dataframe(show, use_container_width=True, hide_index=True)

    st.info(
        "Paper comparison: Tang et al. report average annual logistics savings of about $8.9M and "
        "a 10.6% CO2 reduction. Those proprietary results are not expected to match this synthetic prototype; "
        "the prototype reproduces the network-design decision logic, not the original data."
    )
