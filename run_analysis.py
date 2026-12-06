from pathlib import Path
import pandas as pd

from generate_data import generate
from model import solve_network
from baseline import nearest_feasible_baseline

ROOT = Path(__file__).resolve().parent


def main():
    factories, dcs, cities = generate(out_dir=ROOT / "data")
    baseline = nearest_feasible_baseline(factories, dcs, cities)
    optimized = solve_network(factories, dcs, cities)
    growth = solve_network(factories, dcs, cities, demand_multiplier=1.25)

    if not (baseline.success and optimized.success and growth.success):
        raise RuntimeError("One of the analysis cases was infeasible or failed.")

    savings = baseline.total_cost - optimized.total_cost
    savings_pct = 100 * savings / baseline.total_cost
    growth_delta = growth.total_cost - optimized.total_cost
    growth_delta_pct = 100 * growth_delta / optimized.total_cost

    summary = pd.DataFrame([
        {
            "scenario": "Nearest-feasible baseline",
            "total_cost": baseline.total_cost,
            "open_dcs": len(baseline.open_dcs),
            "avg_delivery_km": baseline.avg_delivery_km,
            "cities_over_300km": baseline.long_distance_cities,
            "avg_dc_utilization": baseline.avg_dc_utilization,
            "comparison": "Reference baseline",
        },
        {
            "scenario": "Optimized",
            "total_cost": optimized.total_cost,
            "open_dcs": len(optimized.open_dcs),
            "avg_delivery_km": optimized.avg_delivery_km,
            "cities_over_300km": optimized.long_distance_cities,
            "avg_dc_utilization": optimized.avg_dc_utilization,
            "comparison": f"{savings_pct:.2f}% lower cost than baseline",
        },
        {
            "scenario": "Optimized, demand +25%",
            "total_cost": growth.total_cost,
            "open_dcs": len(growth.open_dcs),
            "avg_delivery_km": growth.avg_delivery_km,
            "cities_over_300km": growth.long_distance_cities,
            "avg_dc_utilization": growth.avg_dc_utilization,
            "comparison": f"{growth_delta_pct:.2f}% higher cost than base optimized",
        },
    ])
    summary.to_csv(ROOT / "data" / "scenario_summary.csv", index=False)

    optimized.open_dcs.to_csv(ROOT / "data" / "optimized_open_dcs.csv", index=False)
    optimized.assignments.to_csv(ROOT / "data" / "optimized_assignments.csv", index=False)
    growth.open_dcs.to_csv(ROOT / "data" / "growth_open_dcs.csv", index=False)
    growth.assignments.to_csv(ROOT / "data" / "growth_assignments.csv", index=False)

    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
