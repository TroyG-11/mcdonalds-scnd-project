from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


@dataclass
class OptimizationResult:
    success: bool
    status: str
    total_cost: float
    fixed_cost: float
    inbound_cost: float
    outbound_cost: float
    handling_cost: float
    open_dcs: pd.DataFrame
    assignments: pd.DataFrame
    outbound_flows: pd.DataFrame
    factory_flows: pd.DataFrame
    avg_delivery_km: float
    long_distance_cities: int
    avg_dc_utilization: float


def _haversine_matrix(lat1, lon1, lat2, lon2):
    lat1 = np.radians(np.asarray(lat1, dtype=float))[:, None]
    lon1 = np.radians(np.asarray(lon1, dtype=float))[:, None]
    lat2 = np.radians(np.asarray(lat2, dtype=float))[None, :]
    lon2 = np.radians(np.asarray(lon2, dtype=float))[None, :]
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 6371.0088 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def solve_network(
    factories: pd.DataFrame,
    dcs: pd.DataFrame,
    cities: pd.DataFrame,
    demand_multiplier: float = 1.0,
    transport_multiplier: float = 1.0,
    capacity_multiplier: float = 1.0,
    force_open: Optional[Sequence[str]] = None,
    force_closed: Optional[Sequence[str]] = None,
) -> OptimizationResult:
    """Simplified SCND MIP.

    y_j = 1 if DC j is open.
    z_jd = continuous outbound flow from DC j to city d.
    x_fj = continuous inbound flow from factory f to DC j.

    Only facility-open variables are integer. This closely mirrors the paper's
    continuous flow logic while keeping the classroom prototype fast.
    """
    factories = factories.reset_index(drop=True).copy()
    dcs = dcs.reset_index(drop=True).copy()
    cities = cities.reset_index(drop=True).copy()
    F, J, D = len(factories), len(dcs), len(cities)
    if min(F, J, D) == 0:
        raise ValueError("Factories, DCs and cities must be non-empty.")

    demand = cities["demand"].to_numpy(float) * float(demand_multiplier)
    dc_capacity = dcs["capacity"].to_numpy(float) * float(capacity_multiplier)
    factory_capacity = factories["capacity"].to_numpy(float) * float(capacity_multiplier)
    if dc_capacity.sum() + 1e-9 < demand.sum():
        return _empty_result("Infeasible: total DC capacity is below total demand.")
    if factory_capacity.sum() + 1e-9 < demand.sum():
        return _empty_result("Infeasible: total factory capacity is below total demand.")

    fd_km = _haversine_matrix(factories["lat"], factories["lon"], dcs["lat"], dcs["lon"])
    dc_km = _haversine_matrix(dcs["lat"], dcs["lon"], cities["lat"], cities["lon"])
    inbound_per_unit = fd_km * factories["inbound_cost_per_unit_km"].to_numpy(float)[:, None] * transport_multiplier
    outbound_per_unit = dc_km * dcs["outbound_cost_per_unit_km"].to_numpy(float)[:, None] * transport_multiplier
    fixed = dcs["fixed_cost"].to_numpy(float)
    handling = dcs["handling_cost_per_unit"].to_numpy(float)

    # Variable order y[J], z[J,D], x[F,J]
    y0 = 0
    z0 = J
    x0 = J + J * D
    nvar = J + J * D + F * J
    y_idx = lambda j: y0 + j
    z_idx = lambda j, d: z0 + j * D + d
    x_idx = lambda f, j: x0 + f * J + j

    c = np.zeros(nvar)
    for j in range(J):
        c[y_idx(j)] = fixed[j]
        for d in range(D):
            c[z_idx(j, d)] = outbound_per_unit[j, d] + handling[j]
    for f in range(F):
        for j in range(J):
            c[x_idx(f, j)] = inbound_per_unit[f, j]

    integrality = np.zeros(nvar, dtype=int)
    integrality[:J] = 1
    lb = np.zeros(nvar)
    ub = np.full(nvar, np.inf)
    ub[:J] = 1

    rows, cols, vals, lower, upper = [], [], [], [], []
    row = 0
    def add(entries, lo=-np.inf, hi=np.inf):
        nonlocal row
        for idx, val in entries:
            rows.append(row); cols.append(idx); vals.append(val)
        lower.append(lo); upper.append(hi); row += 1

    # Demand satisfaction.
    for d in range(D):
        add([(z_idx(j, d), 1.0) for j in range(J)], demand[d], demand[d])

    # DC capacity and opening link.
    for j in range(J):
        entries = [(z_idx(j, d), 1.0) for d in range(D)] + [(y_idx(j), -dc_capacity[j])]
        add(entries, hi=0.0)

    # Factory capacity.
    for f in range(F):
        add([(x_idx(f, j), 1.0) for j in range(J)], hi=factory_capacity[f])

    # Flow balance at each DC.
    for j in range(J):
        entries = [(x_idx(f, j), 1.0) for f in range(F)] + [(z_idx(j, d), -1.0) for d in range(D)]
        add(entries, 0.0, 0.0)

    name_to_j = {str(name): j for j, name in enumerate(dcs["dc"])}
    for name in force_open or []:
        if name in name_to_j:
            add([(y_idx(name_to_j[name]), 1.0)], 1.0, 1.0)
    for name in force_closed or []:
        if name in name_to_j:
            add([(y_idx(name_to_j[name]), 1.0)], 0.0, 0.0)

    A = coo_matrix((vals, (rows, cols)), shape=(row, nvar)).tocsr()
    result = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(A, np.asarray(lower), np.asarray(upper)),
        options={"time_limit": 25.0, "mip_rel_gap": 1e-7},
    )
    if result.x is None or not result.success:
        return _empty_result(f"Optimization failed: {result.message}")

    sol = result.x
    y = sol[:J]
    z = sol[z0:x0].reshape(J, D)
    x = sol[x0:].reshape(F, J)
    loads = z.sum(axis=1)
    open_mask = y > 0.5

    open_dcs = dcs.loc[open_mask].copy()
    open_dcs["assigned_demand"] = loads[open_mask]
    open_dcs["utilization"] = loads[open_mask] / dc_capacity[open_mask]

    flow_rows = []
    for j in range(J):
        for d in range(D):
            if z[j, d] > 1e-5:
                flow_rows.append({
                    "dc": dcs.loc[j, "dc"], "city": cities.loc[d, "city"],
                    "flow": z[j, d], "distance_km": dc_km[j, d],
                })
    outbound_flows = pd.DataFrame(flow_rows)

    # For manager-friendly map/KPI reporting, each city is labeled by the DC
    # carrying its largest share. Average distance is flow-weighted.
    primary_j = np.argmax(z, axis=0)
    assignments = cities.copy()
    assignments["adjusted_demand"] = demand
    assignments["assigned_dc"] = [dcs.loc[j, "dc"] for j in primary_j]
    assignments["delivery_km"] = [dc_km[j, d] for d, j in enumerate(primary_j)]
    assignments["primary_share"] = [z[j, d] / demand[d] if demand[d] else 0 for d, j in enumerate(primary_j)]
    assignments["long_distance"] = assignments["delivery_km"] > 300.0

    frows = []
    for f in range(F):
        for j in range(J):
            if x[f, j] > 1e-5:
                frows.append({
                    "factory": factories.loc[f, "factory"], "dc": dcs.loc[j, "dc"],
                    "flow": x[f, j], "distance_km": fd_km[f, j],
                })
    factory_flows = pd.DataFrame(frows)

    fixed_cost = float(fixed @ y)
    outbound_cost = float(np.sum(z * outbound_per_unit))
    handling_cost = float(np.sum(z * handling[:, None]))
    inbound_cost = float(np.sum(x * inbound_per_unit))
    total_cost = fixed_cost + outbound_cost + handling_cost + inbound_cost
    avg_km = float(np.sum(z * dc_km) / demand.sum())
    avg_util = float(open_dcs["utilization"].mean()) if len(open_dcs) else 0.0

    return OptimizationResult(
        True, str(result.message), total_cost, fixed_cost, inbound_cost, outbound_cost,
        handling_cost, open_dcs, assignments, outbound_flows, factory_flows, avg_km,
        int(assignments["long_distance"].sum()), avg_util,
    )


def _empty_result(status: str) -> OptimizationResult:
    return OptimizationResult(
        False, status, *(float("nan"),) * 5,
        pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
        float("nan"), 0, float("nan")
    )
