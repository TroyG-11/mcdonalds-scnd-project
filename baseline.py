from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd

from model import _haversine_matrix


@dataclass
class BaselineResult:
    success: bool
    total_cost: float
    fixed_cost: float
    inbound_cost: float
    outbound_cost: float
    handling_cost: float
    assignments: pd.DataFrame
    open_dcs: pd.DataFrame
    avg_delivery_km: float
    long_distance_cities: int
    avg_dc_utilization: float


def nearest_feasible_baseline(
    factories: pd.DataFrame,
    dcs: pd.DataFrame,
    cities: pd.DataFrame,
    demand_multiplier: float = 1.0,
    transport_multiplier: float = 1.0,
    capacity_multiplier: float = 1.0,
) -> BaselineResult:
    """Simple 'before' policy: choose a compact feasible DC set, then greedily
    assign each city to the nearest open DC with remaining capacity.

    This is intentionally a heuristic, not an optimizer.
    """
    factories = factories.reset_index(drop=True).copy()
    dcs = dcs.reset_index(drop=True).copy()
    cities = cities.reset_index(drop=True).copy()
    demand = cities["demand"].to_numpy(float) * demand_multiplier
    caps = dcs["capacity"].to_numpy(float) * capacity_multiplier

    dc_city_km = _haversine_matrix(dcs["lat"], dcs["lon"], cities["lat"], cities["lon"])
    weights = demand / demand.sum()
    score = (dc_city_km * weights[None, :]).sum(axis=1)
    order = np.argsort(score)

    # Open the smallest number of geographically central DCs that provides a
    # 7% capacity cushion. This mimics a simple planning heuristic.
    selected = []
    cap = 0.0
    target = demand.sum() * 1.07
    for j in order:
        selected.append(j)
        cap += caps[j]
        if cap >= target:
            break
    if cap < demand.sum():
        return BaselineResult(False, *(float("nan"),) * 5, pd.DataFrame(), pd.DataFrame(), float("nan"), 0, float("nan"))

    remaining = {j: caps[j] for j in selected}
    assigned = np.full(len(cities), -1, dtype=int)

    # Assign largest cities first to reduce avoidable capacity failures.
    city_order = np.argsort(-demand)
    for d in city_order:
        for j in sorted(selected, key=lambda jj: dc_city_km[jj, d]):
            if remaining[j] + 1e-9 >= demand[d]:
                assigned[d] = j
                remaining[j] -= demand[d]
                break
        if assigned[d] < 0:
            # Add the nearest unopened DC that can hold this city's demand.
            unopened = [j for j in order if j not in selected and caps[j] >= demand[d]]
            if not unopened:
                return BaselineResult(False, *(float("nan"),) * 5, pd.DataFrame(), pd.DataFrame(), float("nan"), 0, float("nan"))
            j = min(unopened, key=lambda jj: dc_city_km[jj, d])
            selected.append(j)
            remaining[j] = caps[j] - demand[d]
            assigned[d] = j

    # Allocate each DC's total demand to the cheapest feasible factory first.
    fd_km = _haversine_matrix(factories["lat"], factories["lon"], dcs["lat"], dcs["lon"])
    factory_remaining = factories["capacity"].to_numpy(float) * capacity_multiplier
    inbound_rate = factories["inbound_cost_per_unit_km"].to_numpy(float)
    inbound_cost = 0.0
    loads = {j: float(demand[assigned == j].sum()) for j in selected}
    for j in sorted(selected, key=lambda jj: loads[jj], reverse=True):
        need = loads[j]
        for f in np.argsort(fd_km[:, j] * inbound_rate):
            qty = min(need, factory_remaining[f])
            if qty > 0:
                inbound_cost += qty * fd_km[f, j] * inbound_rate[f] * transport_multiplier
                factory_remaining[f] -= qty
                need -= qty
            if need <= 1e-8:
                break
        if need > 1e-6:
            return BaselineResult(False, *(float("nan"),) * 5, pd.DataFrame(), pd.DataFrame(), float("nan"), 0, float("nan"))

    fixed_cost = float(dcs.loc[selected, "fixed_cost"].sum())
    handling_cost = 0.0
    outbound_cost = 0.0
    delivery = []
    for d, j in enumerate(assigned):
        handling_cost += demand[d] * float(dcs.loc[j, "handling_cost_per_unit"])
        outbound_cost += (
            demand[d]
            * dc_city_km[j, d]
            * float(dcs.loc[j, "outbound_cost_per_unit_km"])
            * transport_multiplier
        )
        delivery.append(dc_city_km[j, d])

    assn = cities.copy()
    assn["adjusted_demand"] = demand
    assn["assigned_dc"] = [dcs.loc[j, "dc"] for j in assigned]
    assn["delivery_km"] = delivery
    assn["long_distance"] = assn["delivery_km"] > 300

    od = dcs.loc[selected].copy()
    od["assigned_demand"] = [loads[j] for j in selected]
    od["utilization"] = [loads[j] / caps[j] for j in selected]

    total = fixed_cost + handling_cost + outbound_cost + inbound_cost
    return BaselineResult(
        success=True,
        total_cost=total,
        fixed_cost=fixed_cost,
        inbound_cost=float(inbound_cost),
        outbound_cost=float(outbound_cost),
        handling_cost=float(handling_cost),
        assignments=assn,
        open_dcs=od,
        avg_delivery_km=float(np.average(assn["delivery_km"], weights=demand)),
        long_distance_cities=int(assn["long_distance"].sum()),
        avg_dc_utilization=float(od["utilization"].mean()),
    )
