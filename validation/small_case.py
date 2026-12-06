from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import solve_network


def build_case():
    factories = pd.DataFrame([
        {"factory": "F1", "region": "Test", "lat": 30.0, "lon": 110.0,
         "capacity": 30, "inbound_cost_per_unit_km": 0.0}
    ])
    dcs = pd.DataFrame([
        {"dc": "A", "region": "Test", "lat": 30.0, "lon": 110.0, "capacity": 20,
         "fixed_cost": 50.0, "handling_cost_per_unit": 0.0,
         "outbound_cost_per_unit_km": 0.0},
        {"dc": "B", "region": "Test", "lat": 30.0, "lon": 110.0, "capacity": 20,
         "fixed_cost": 50.0, "handling_cost_per_unit": 0.0,
         "outbound_cost_per_unit_km": 0.0},
    ])
    cities = pd.DataFrame([
        {"city": "C1", "region": "Test", "lat": 30.0, "lon": 110.0, "demand": 10},
        {"city": "C2", "region": "Test", "lat": 30.0, "lon": 110.0, "demand": 10},
        {"city": "C3", "region": "Test", "lat": 30.0, "lon": 110.0, "demand": 10},
    ])
    return factories, dcs, cities


def main():
    factories, dcs, cities = build_case()
    # With zero transportation/handling cost, total demand 30 and capacity 20
    # per DC, both DCs MUST open. Hand solution: 50 + 50 = $100.
    expected = 100.0
    result = solve_network(factories, dcs, cities)
    print("Expected hand solution: $100.00")
    print(f"App model solution:      ${result.total_cost:.2f}")
    print("Open DCs:", ", ".join(result.open_dcs["dc"].tolist()))
    assert result.success
    assert abs(result.total_cost - expected) < 1e-6, result.total_cost
    assert set(result.open_dcs["dc"]) == {"A", "B"}
    print("VALIDATION PASS")


if __name__ == "__main__":
    main()
