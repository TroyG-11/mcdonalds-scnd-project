# McDonald's China Supply Chain Network Design Prototype

**Course:** MGMT 4100 Quantitative Methods for Business, Fall 2026  
**Group 5:** Troy Guan, Devin Lau, Ben Pascavis  
**Paper:** Shouwei Tang et al. (2025), *McDonald's China Adopts Operations Research for Network Design*, INFORMS Journal on Applied Analytics 55(1), 36-47. DOI: 10.1287/inte.2024.0179.

## What this prototype does

This app rebuilds the central decision logic of the paper at classroom scale. It models a three-layer network:

**Factories -> Distribution Centers (DCs) -> City demand points**

The mixed-integer program chooses which candidate DCs to open and how much product should flow from factories through open DCs to cities while minimizing annual synthetic logistics cost.

The paper's real SCND model is substantially larger: it includes multiple years, product/SKU detail, storage and safety stock, multiple storage areas, opening/closing timing, and uncertainty. The authors themselves aggregate store demand to cities and reduce SKU detail to make the model computationally tractable. Our project continues that simplification for a small, reproducible classroom prototype.

## Model

### Decision variables

- `y_j` = 1 if candidate DC `j` is open; 0 otherwise.
- `z_jd` = continuous shipment flow from DC `j` to city `d`.
- `x_fj` = continuous shipment flow from factory `f` to DC `j`.

### Objective

Minimize:

1. fixed cost of open DCs,
2. factory-to-DC transportation cost,
3. DC-to-city transportation cost,
4. DC handling cost.

### Constraints

- Every city's demand must be satisfied.
- Total outbound flow from a DC cannot exceed its capacity, and a closed DC has zero capacity.
- Factory shipments cannot exceed factory capacity.
- Flow into every DC equals flow out.
- `y_j` is binary; shipment flows are nonnegative.

## Simplifications from the paper

| Full paper | Classroom prototype | Why |
|---|---|---|
| Multi-year roadmap through 2028 | One planning period | Keeps the model understandable and fast |
| Roughly 10,000 store-level demand points before aggregation | 80 synthetic city demand points | Reproduces the paper's city aggregation idea |
| Roughly 200 potential DC locations | 20 candidate DCs | Keeps the public app responsive |
| 100+ production sites | 5 factories | Preserves the factory layer without unnecessary scale |
| About 150 aggregated SKU groups | One aggregated product | Avoids a large product dimension |
| Frozen/chilled/dry storage, safety stock, inventory | One DC capacity | Focuses on network design |
| Stochastic/multi-scenario future | Interactive manager what-if controls | Demonstrates scenario analysis simply |

## Synthetic data

`generate_data.py` creates the entire dataset with **random seed 42**.

Scale:

- 5 factories
- 20 candidate DCs
- 80 synthetic city demand points

The locations, demands, capacities and costs are synthetic and are **not** proprietary McDonald's data. The structure and scale are anchored to the paper's reported network design, aggregation and GUI concepts. Total DC and factory capacity are generated at about 1.40 times baseline demand so the model remains feasible under the +25% demand demonstration while still forcing meaningful capacity tradeoffs.

## Baseline

The "before" comparison is a **nearest-feasible-center heuristic**:

1. Rank candidate DCs by weighted average distance to demand.
2. Open the smallest centrally located set that provides a capacity cushion.
3. Assign the largest cities first to the nearest open DC with available capacity.
4. Allocate each DC's demand to the cheapest feasible factory.

This is intentionally a heuristic; the MIP optimizes the full network simultaneously.

## Validation check

Run:

```bash
python validation/small_case.py
```

Independent hand case:

- 1 factory
- 2 candidate DCs
- 3 cities
- each city demand = 10
- each DC capacity = 20
- each DC fixed cost = $50
- all transportation and handling costs = $0

Total demand is 30, so no single DC can serve all demand. Both DCs must open. The known hand answer is therefore:

**$50 + $50 = $100.**

The solver returns **$100 and both DCs open**, so the validation passes.

## Baseline results from seed 42

Run:

```bash
python run_analysis.py
```

Current reproducible results:

| Scenario | Cost | Open DCs | Avg delivery km | Cities >300 km | Avg DC utilization |
|---|---:|---:|---:|---:|---:|
| Nearest-feasible baseline | $21.066M | 16 | 327.6 | 44 | 91.5% |
| Optimized MIP | $17.168M | 14 | 299.5 | 37 | 98.8% |
| Optimized, demand +25% | $23.238M | 18 | 362.6 | 42 | 97.6% |

The optimized baseline-demand network reduces synthetic total cost by **$3.898M (18.5%)** versus the heuristic.

These numbers are synthetic results from this prototype. They should **not** be presented as McDonald's actual savings.

## Paper comparison

Tang et al. report that the real project produced average annual savings of about **$8.9 million** and a **10.6% CO2 reduction**. The paper also describes using a GUI with scenario controls and KPIs such as long-distance deliveries over **300 km**. Our app reproduces those ideas at classroom scale, but it does not use the proprietary McDonald's network or attempt to reproduce the paper's exact result.

## Manager controls in the app

- Demand growth
- Transportation-cost multiplier
- Capacity multiplier
- Force selected DCs open
- Force selected DCs closed

Outputs include:

- optimized annual cost,
- open DC count,
- average delivery distance,
- cities more than 300 km from their primary DC,
- average DC utilization,
- baseline-vs-optimized table,
- network map,
- cost breakdown,
- open-DC utilization table.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Upload this folder to a GitHub repository.
2. Sign in to Streamlit Community Cloud.
3. Create an app from the repository.
4. Set the main file to `app.py`.
5. Deploy and test the public link in a logged-out/incognito browser.

The app requires no secrets or private data.

## Files

- `app.py` - Streamlit manager interface
- `model.py` - mixed-integer optimization model
- `baseline.py` - nearest-feasible-center heuristic
- `generate_data.py` - reproducible synthetic data generator
- `run_analysis.py` - produces baseline/optimized/what-if results
- `validation/small_case.py` - independent known-answer check
- `data/` - generated CSVs and scenario outputs
- `requirements.txt` - deployment dependencies

## Source

Tang, S., Wang, L., Shi, Y., Li, A., Lin, K., Xiang, C., Niu, S., Zhou, S., Liu, M., & Tang, H. (2025). McDonald's China Adopts Operations Research for Network Design. *INFORMS Journal on Applied Analytics, 55*(1), 36-47. https://doi.org/10.1287/inte.2024.0179
