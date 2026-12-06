from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42

# Synthetic geography shaped to resemble the broad east/south/central/west
# concentration of a nationwide China network. Coordinates are synthetic and
# are NOT McDonald's proprietary locations.
REGIONS = {
    "East": (31.2, 121.3, 2.8, 3.2, 0.46),
    "South": (23.4, 113.3, 2.5, 3.0, 0.24),
    "Central": (30.7, 114.3, 3.2, 4.0, 0.20),
    "West": (30.6, 104.1, 4.2, 5.0, 0.10),
}


def _sample_points(rng: np.random.Generator, n: int):
    names = list(REGIONS)
    probs = np.array([REGIONS[k][4] for k in names], dtype=float)
    probs /= probs.sum()
    choices = rng.choice(names, size=n, p=probs)
    rows = []
    for i, region in enumerate(choices):
        lat0, lon0, lat_sd, lon_sd, _ = REGIONS[region]
        lat = np.clip(rng.normal(lat0, lat_sd), 18.5, 47.0)
        lon = np.clip(rng.normal(lon0, lon_sd), 82.0, 131.0)
        rows.append((region, float(lat), float(lon)))
    return rows


def generate(seed: int = SEED, out_dir: str | Path = "data"):
    rng = np.random.default_rng(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 80 city-level demand points, consistent with the project's intentionally
    # scaled-down version of the paper's city-level aggregation approach.
    city_points = _sample_points(rng, 80)
    city_rows = []
    for i, (region, lat, lon) in enumerate(city_points, start=1):
        # Lognormal demand produces a realistic mix of small and large markets.
        base = rng.lognormal(mean=7.55, sigma=0.45)
        regional = {"East": 1.20, "South": 1.08, "Central": 1.00, "West": 0.78}[region]
        demand = int(np.clip(round(base * regional / 50) * 50, 700, 6500))
        city_rows.append({
            "city": f"City_{i:02d}",
            "region": region,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "demand": demand,
        })
    cities = pd.DataFrame(city_rows)

    # Candidate DCs are placed near demand clusters, with enough total
    # capacity to be feasible but tight enough to force meaningful tradeoffs.
    dc_points = _sample_points(rng, 20)
    total_demand = cities["demand"].sum()
    target_total_capacity = total_demand * 1.40
    raw_caps = rng.uniform(0.75, 1.25, size=20)
    raw_caps /= raw_caps.sum()
    capacities = np.maximum(8500, raw_caps * target_total_capacity)
    capacities *= target_total_capacity / capacities.sum()

    dc_rows = []
    for i, ((region, lat, lon), cap) in enumerate(zip(dc_points, capacities), start=1):
        fixed = rng.uniform(0.72, 1.22) * 1_250_000
        handling = rng.uniform(1.35, 2.65)
        out_cost = rng.uniform(0.009, 0.014)
        dc_rows.append({
            "dc": f"DC_{i:02d}",
            "region": region,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "capacity": int(round(cap / 50) * 50),
            "fixed_cost": round(fixed, 2),
            "handling_cost_per_unit": round(handling, 4),
            "outbound_cost_per_unit_km": round(out_cost, 5),
        })
    dcs = pd.DataFrame(dc_rows)

    # Five factories, spread across the major synthetic regions.
    factory_seed_regions = ["East", "East", "South", "Central", "West"]
    total_factory_capacity = total_demand * 1.40
    raw = rng.uniform(0.85, 1.15, size=5)
    raw /= raw.sum()
    factory_caps = raw * total_factory_capacity
    factory_rows = []
    for i, (region, cap) in enumerate(zip(factory_seed_regions, factory_caps), start=1):
        lat0, lon0, lat_sd, lon_sd, _ = REGIONS[region]
        lat = np.clip(rng.normal(lat0, lat_sd * 0.65), 18.5, 47.0)
        lon = np.clip(rng.normal(lon0, lon_sd * 0.65), 82.0, 131.0)
        factory_rows.append({
            "factory": f"Factory_{i:02d}",
            "region": region,
            "lat": round(float(lat), 5),
            "lon": round(float(lon), 5),
            "capacity": int(round(cap / 50) * 50),
            "inbound_cost_per_unit_km": round(rng.uniform(0.006, 0.010), 5),
        })
    factories = pd.DataFrame(factory_rows)

    # Correct any rounding shortfalls.
    if dcs["capacity"].sum() < total_demand * 1.18:
        dcs.loc[dcs["capacity"].idxmax(), "capacity"] += int(total_demand * 0.10)
    if factories["capacity"].sum() < total_demand * 1.05:
        factories.loc[factories["capacity"].idxmax(), "capacity"] += int(total_demand * 0.08)

    cities.to_csv(out_dir / "cities.csv", index=False)
    dcs.to_csv(out_dir / "dcs.csv", index=False)
    factories.to_csv(out_dir / "factories.csv", index=False)
    return factories, dcs, cities


if __name__ == "__main__":
    generate()
    print("Generated reproducible synthetic data with seed 42.")
