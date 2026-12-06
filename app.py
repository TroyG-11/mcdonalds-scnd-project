from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from baseline import nearest_feasible_baseline
from generate_data import generate
from model import solve_network

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

# Restrained palette: McDonald's-inspired accents, not a restaurant-themed UI.
YELLOW = "#FFBC0D"
RED = "#DA291C"
INK = "#202124"
MUTED = "#6B7280"
LIGHT = "#E5E7EB"
SOFT_YELLOW = "#FFF6D6"

st.set_page_config(
    page_title="Network Design Studio | McDonald's China SCND",
    page_icon="📍",
    layout="wide",
)


@st.cache_data
def load_data():
    if not (DATA / "cities.csv").exists():
        generate(out_dir=DATA)
    return (
        pd.read_csv(DATA / "factories.csv"),
        pd.read_csv(DATA / "dcs.csv"),
        pd.read_csv(DATA / "cities.csv"),
    )


def run_scenario(
    factories,
    dcs,
    cities,
    demand_growth,
    transport_mult,
    capacity_mult,
    forced_open,
    forced_closed,
):
    dm = 1 + demand_growth
    baseline = nearest_feasible_baseline(
        factories,
        dcs,
        cities,
        demand_multiplier=dm,
        transport_multiplier=transport_mult,
        capacity_multiplier=capacity_mult,
    )
    result = solve_network(
        factories,
        dcs,
        cities,
        demand_multiplier=dm,
        transport_multiplier=transport_mult,
        capacity_multiplier=capacity_mult,
        force_open=forced_open,
        force_closed=forced_closed,
    )
    return baseline, result


def money_m(value):
    return f"${value / 1e6:,.2f}M"


def make_network_map(factories, dcs, cities, result):
    fig = go.Figure()

    # Demand points intentionally recede visually; decisions stay prominent.
    fig.add_trace(
        go.Scattergeo(
            lon=cities["lon"],
            lat=cities["lat"],
            mode="markers",
            name="City demand",
            marker=dict(size=5, color="#A7ADB5", opacity=0.50),
            text=[f"{r.city}<br>Demand: {r.demand:,.0f}" for r in cities.itertuples()],
            hovertemplate="%{text}<extra></extra>",
        )
    )

    # Candidate DCs are visible but quiet.
    fig.add_trace(
        go.Scattergeo(
            lon=dcs["lon"],
            lat=dcs["lat"],
            mode="markers",
            name="Candidate DC",
            marker=dict(
                size=8,
                color="#FFFFFF",
                line=dict(color="#7C838C", width=1.2),
                symbol="square",
                opacity=0.85,
            ),
            text=dcs["dc"],
            hovertemplate="%{text}<extra>Candidate DC</extra>",
        )
    )

    # Open facilities carry the primary visual emphasis.
    fig.add_trace(
        go.Scattergeo(
            lon=result.open_dcs["lon"],
            lat=result.open_dcs["lat"],
            mode="markers",
            name="Open DC",
            marker=dict(
                size=14,
                color=YELLOW,
                line=dict(color=INK, width=1.5),
                symbol="square",
            ),
            text=[
                f"{r.dc}<br>Utilization: {100 * r.utilization:.1f}%<br>Assigned demand: {r.assigned_demand:,.0f}"
                for r in result.open_dcs.itertuples()
            ],
            hovertemplate="%{text}<extra>Open DC</extra>",
        )
    )

    fig.add_trace(
        go.Scattergeo(
            lon=factories["lon"],
            lat=factories["lat"],
            mode="markers",
            name="Factory",
            marker=dict(size=12, color=RED, line=dict(color="#FFFFFF", width=1), symbol="diamond"),
            text=factories["factory"],
            hovertemplate="%{text}<extra>Factory</extra>",
        )
    )

    fig.update_geos(
        scope="asia",
        projection_type="natural earth",
        showland=True,
        landcolor="#F1F2F3",
        showocean=True,
        oceancolor="#FAFAF8",
        showlakes=False,
        showcountries=True,
        countrycolor="#D7DADF",
        coastlinecolor="#D7DADF",
        lataxis_range=[17, 50],
        lonaxis_range=[78, 135],
    )
    fig.update_layout(
        height=610,
        margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=0.01,
            xanchor="left",
            x=0.01,
            bgcolor="rgba(255,255,255,0.86)",
        ),
    )
    return fig


def make_cost_chart(baseline, result):
    labels = ["Fixed DC", "Inbound", "Outbound", "Handling"]
    baseline_vals = [
        baseline.fixed_cost,
        baseline.inbound_cost,
        baseline.outbound_cost,
        baseline.handling_cost,
    ]
    optimized_vals = [
        result.fixed_cost,
        result.inbound_cost,
        result.outbound_cost,
        result.handling_cost,
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Before: heuristic",
            y=labels,
            x=baseline_vals,
            orientation="h",
            marker_color="#B8BDC4",
            hovertemplate="%{y}: $%{x:,.0f}<extra>Before</extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Optimized network",
            y=labels,
            x=optimized_vals,
            orientation="h",
            marker_color=YELLOW,
            marker_line=dict(color=INK, width=0.6),
            hovertemplate="%{y}: $%{x:,.0f}<extra>Optimized</extra>",
        )
    )
    fig.update_layout(
        barmode="group",
        height=330,
        margin=dict(l=0, r=5, t=15, b=0),
        xaxis_title="Annual cost ($)",
        yaxis_title=None,
        legend=dict(orientation="h", y=1.10, x=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=True, gridcolor="#E9EAEC", zeroline=False)
    fig.update_yaxes(showgrid=False)
    return fig


factories, dcs, cities = load_data()

# ---------- Scenario controls ----------
with st.sidebar:
    st.markdown("### Scenario controls")
    st.caption("Change assumptions, then solve once. The current result stays visible while you edit.")

    with st.form("scenario_form"):
        demand_growth_pct = st.slider(
            "Demand growth",
            min_value=-10,
            max_value=40,
            value=0,
            step=5,
            help="Scales demand at every city demand point.",
        )
        transport_mult = st.slider(
            "Freight cost index",
            min_value=0.75,
            max_value=1.50,
            value=1.00,
            step=0.05,
            help="1.00 is the synthetic base transportation cost.",
        )
        capacity_mult = st.slider(
            "Capacity index",
            min_value=0.80,
            max_value=1.40,
            value=1.00,
            step=0.05,
            help="Scales both factory and DC capacity.",
        )

        with st.expander("Management overrides"):
            forced_open = st.multiselect("Must open", dcs["dc"].tolist())
            forced_closed = st.multiselect("Must close", dcs["dc"].tolist())

        submitted = st.form_submit_button(
            "Optimize scenario",
            type="primary",
            icon=":material/play_arrow:",
            use_container_width=True,
        )

    st.caption("Model: mixed-integer network design · SciPy/HiGHS")

# Initialize one useful result instead of presenting an empty dashboard.
if "scenario" not in st.session_state:
    base, opt = run_scenario(factories, dcs, cities, 0.0, 1.0, 1.0, [], [])
    st.session_state.scenario = {
        "baseline": base,
        "result": opt,
        "demand_growth": 0.0,
        "transport_mult": 1.0,
        "capacity_mult": 1.0,
        "forced_open": [],
        "forced_closed": [],
    }

if submitted:
    overlap = sorted(set(forced_open).intersection(forced_closed))
    if overlap:
        st.sidebar.error(f"A DC cannot be both forced open and closed: {', '.join(overlap)}")
    else:
        with st.spinner("Solving network design..."):
            base, opt = run_scenario(
                factories,
                dcs,
                cities,
                demand_growth_pct / 100,
                transport_mult,
                capacity_mult,
                forced_open,
                forced_closed,
            )
        if not opt.success:
            st.sidebar.error(opt.status)
        elif not base.success:
            st.sidebar.error("The comparison heuristic is infeasible under this scenario.")
        else:
            st.session_state.scenario = {
                "baseline": base,
                "result": opt,
                "demand_growth": demand_growth_pct / 100,
                "transport_mult": transport_mult,
                "capacity_mult": capacity_mult,
                "forced_open": forced_open,
                "forced_closed": forced_closed,
            }
            st.sidebar.success("Scenario solved")

scenario = st.session_state.scenario
baseline = scenario["baseline"]
result = scenario["result"]

if not result.success:
    st.error(result.status)
    st.stop()

savings = baseline.total_cost - result.total_cost
savings_pct = 100 * savings / baseline.total_cost
open_delta = len(baseline.open_dcs) - len(result.open_dcs)
distance_delta = baseline.avg_delivery_km - result.avg_delivery_km
long_delta = baseline.long_distance_cities - result.long_distance_cities

# ---------- Header: editorial, not dashboard boilerplate ----------
st.markdown(":gray-badge[MGMT 4100 · Edelman rebuild] :primary-badge[SCND prototype]")
st.title("Network Design Studio")
st.markdown(
    "**McDonald's China supply-chain network design, rebuilt at classroom scale.**  "
    "Use the model to test how demand, freight economics, and capacity change the DC footprint."
)
st.caption(
    "Synthetic data · fixed random seed 42 · 5 factories · 20 candidate DCs · 80 city demand points"
)

# ---------- Decision strip: only three headline numbers ----------
headline = st.columns([1.15, 1, 1], gap="medium")
with headline[0]:
    with st.container(border=True):
        st.caption("OPTIMIZED ANNUAL COST")
        st.metric(
            "Network cost",
            money_m(result.total_cost),
            f"-{savings_pct:.1f}% vs heuristic" if savings >= 0 else f"+{-savings_pct:.1f}% vs heuristic",
            delta_color="inverse",
            label_visibility="collapsed",
        )
with headline[1]:
    with st.container(border=True):
        st.caption("NETWORK FOOTPRINT")
        st.metric(
            "Open DCs",
            f"{len(result.open_dcs)} of {len(dcs)}",
            f"{abs(open_delta)} fewer vs heuristic" if open_delta > 0 else (f"{abs(open_delta)} more vs heuristic" if open_delta < 0 else "same as heuristic"),
            delta_color="off",
            label_visibility="collapsed",
        )
with headline[2]:
    with st.container(border=True):
        st.caption("DELIVERY REACH")
        st.metric(
            "Average delivery distance",
            f"{result.avg_delivery_km:,.0f} km",
            f"{distance_delta:+.0f} km improvement" if distance_delta >= 0 else f"{-distance_delta:.0f} km worse",
            label_visibility="collapsed",
        )

st.space("small")

# ---------- Primary workspace: map + concise decision memo ----------
map_col, memo_col = st.columns([2.15, 0.85], gap="large")
with map_col:
    st.markdown("### Network footprint")
    st.caption("Open DCs are highlighted in yellow; factories in red. Candidate DCs remain visible for context.")
    st.plotly_chart(make_network_map(factories, dcs, cities, result), use_container_width=True)

with memo_col:
    st.markdown("### Decision brief")
    with st.container(border=True):
        if savings >= 0:
            st.markdown(f"**Save {money_m(savings)} per year** versus the nearest-feasible planning heuristic.")
        else:
            st.markdown(f"**Cost increases by {money_m(abs(savings))}** versus the heuristic under these constraints.")

        if long_delta > 0:
            st.markdown(f"**{long_delta} fewer** cities have a primary delivery distance above 300 km.")
        elif long_delta < 0:
            st.markdown(f"**{abs(long_delta)} more** cities have a primary delivery distance above 300 km.")
        else:
            st.markdown("The number of cities above 300 km is unchanged.")

        st.markdown(f"Average utilization across open DCs is **{100 * result.avg_dc_utilization:.1f}%**.")

    st.markdown("#### Scenario")
    st.markdown(
        f":primary-badge[Demand {scenario['demand_growth']:+.0%}] "
        f":gray-badge[Freight {scenario['transport_mult']:.2f}×] "
        f":gray-badge[Capacity {scenario['capacity_mult']:.2f}×]"
    )
    if scenario["forced_open"]:
        st.caption("Must open: " + ", ".join(scenario["forced_open"]))
    if scenario["forced_closed"]:
        st.caption("Must close: " + ", ".join(scenario["forced_closed"]))

    st.markdown("#### Why the model changed it")
    st.caption(
        "The heuristic makes local nearest-center choices. The MIP chooses facility openings and flows together, "
        "trading fixed facility cost against inbound/outbound transportation and handling cost."
    )

# ---------- Secondary detail: progressive disclosure ----------
st.markdown("### Compare the plan")
summary_tab, economics_tab, operations_tab, method_tab = st.tabs(
    ["Before vs optimized", "Cost structure", "Operations", "Model & provenance"]
)

with summary_tab:
    comparison = pd.DataFrame(
        {
            "Measure": [
                "Annual network cost",
                "Open DCs",
                "Average delivery distance",
                "Cities over 300 km",
                "Average open-DC utilization",
            ],
            "Before: nearest-feasible heuristic": [
                money_m(baseline.total_cost),
                f"{len(baseline.open_dcs)}",
                f"{baseline.avg_delivery_km:,.0f} km",
                f"{baseline.long_distance_cities}",
                f"{100 * baseline.avg_dc_utilization:.1f}%",
            ],
            "Optimized network": [
                money_m(result.total_cost),
                f"{len(result.open_dcs)}",
                f"{result.avg_delivery_km:,.0f} km",
                f"{result.long_distance_cities}",
                f"{100 * result.avg_dc_utilization:.1f}%",
            ],
        }
    )
    st.dataframe(comparison, hide_index=True, use_container_width=True)
    st.caption(
        "The baseline is intentionally simple: it opens a compact feasible set of DCs and assigns cities greedily to the nearest DC with capacity."
    )

with economics_tab:
    st.plotly_chart(make_cost_chart(baseline, result), use_container_width=True)
    st.caption(
        "Cost components are shown separately so the trade-off is visible: an optimized plan may spend more in one component to reduce total network cost."
    )

with operations_tab:
    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown("#### Open distribution centers")
        open_show = result.open_dcs[["dc", "region", "capacity", "assigned_demand", "utilization"]].copy()
        open_show["utilization"] = (100 * open_show["utilization"]).round(1)
        open_show = open_show.rename(
            columns={
                "dc": "DC",
                "region": "Region",
                "capacity": "Capacity",
                "assigned_demand": "Assigned demand",
                "utilization": "Utilization (%)",
            }
        )
        st.dataframe(open_show, hide_index=True, use_container_width=True)
    with right:
        st.markdown("#### Longest primary deliveries")
        long_show = result.assignments.nlargest(10, "delivery_km")[
            ["city", "region", "assigned_dc", "delivery_km", "adjusted_demand"]
        ].copy()
        long_show["delivery_km"] = long_show["delivery_km"].round(0)
        long_show = long_show.rename(
            columns={
                "city": "City",
                "region": "Region",
                "assigned_dc": "Primary DC",
                "delivery_km": "Distance (km)",
                "adjusted_demand": "Demand",
            }
        )
        st.dataframe(long_show, hide_index=True, use_container_width=True)

with method_tab:
    st.markdown("#### What this prototype reproduces")
    st.write(
        "A three-layer factory → distribution-center → demand-point network, with facility-opening decisions, "
        "capacity constraints, flow balance, and total-cost minimization."
    )
    st.markdown("#### What was simplified")
    st.write(
        "One planning period; aggregated demand; no SKU dimension; no frozen/chilled/dry sub-capacities; "
        "no safety-stock logic; synthetic rather than proprietary McDonald's data."
    )
    st.markdown("#### Paper comparison")
    st.write(
        "Tang et al. report about $8.9M in average annual logistics savings and a 10.6% CO₂ reduction. "
        "Those proprietary results are a reference point, not a target for this synthetic model."
    )
    st.caption(
        "Source: Tang et al. (2025), “McDonald's China Adopts Operations Research for Network Design,” "
        "INFORMS Journal on Applied Analytics 55(1), 36–47."
    )
