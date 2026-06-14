# AutoVerse Dataset Accuracy Plan

## The Problem

The current `car_dataset_india.csv` (10,000 rows) was fully synthetically generated. Every column was independently randomized with no per-model constraints, producing physically impossible combinations:

| Column | Current state | Example of wrong data |
|---|---|---|
| `fuel_type` | Random across all 4 options | Kia EV6 with Petrol, Maruti Swift with Electric |
| `transmission` | Random Automatic/Manual | Kia EV6 with Manual gearbox |
| `seats` | Random from [4, 5, 6, 7] | Honda Amaze 7-seater, Mahindra Thar 6-seater |
| `price` | ₹4L–₹35L for every model | Renault Kwid at ₹34L, Toyota Camry at ₹5L |
| `mileage` | 10–30 kmpl for every model | Kia EV6 showing 28 kmpl, Fortuner showing 30 kmpl |
| `engine_cc` | 800–2500cc for every model | Kia EV6 with 2400cc, Kwid with 2000cc |

---

## Option A — Fix Existing Rows (6 Patch Scripts)

### What it does
Six correction scripts, each updating one column across all 10,000 rows using a real-world per-model config. Run sequentially; each script is independent.

### Scripts to build

| Script | What it fixes |
|---|---|
| `fix_seats.py` | **Already built.** Corrects seat counts using real seating configs per model |
| `fix_fuel_types.py` | Corrects fuel_type per model (e.g. EV6 → Electric only, Swift → Petrol/CNG only) |
| `fix_transmissions.py` | Corrects transmission per model (e.g. EV6 → no gearbox label, Carnival → Auto only) |
| `fix_prices.py` | Sets realistic price ranges per model and re-randomizes within those bounds |
| `fix_mileage.py` | Sets realistic mileage per model+fuel_type; EVs get NULL (no kmpl) |
| `fix_engine_cc.py` | Sets real engine CC per model+fuel_type; EVs get NULL |

### Execution order (matters — fuel_type must be fixed before mileage/engine_cc)

```
1. fix_fuel_types.py      ← fixes the foundation (other scripts depend on correct fuel_type)
2. fix_transmissions.py   ← depends on correct fuel_type
3. fix_seats.py           ← model-level only, no dependency
4. fix_prices.py          ← model-level only, no dependency
5. fix_mileage.py         ← depends on correct fuel_type for EV NULL logic
6. fix_engine_cc.py       ← depends on correct fuel_type for EV NULL logic
```

### Pros
- **Image URLs preserved** — all 10,000 rows already have `image_url` and `gallery_images` fetched; no re-scraping needed
- **View counts preserved** — `view_count` and `compare_count` columns intact
- **Car IDs unchanged** — no broken references in any foreign keys or frontend URLs
- **Incremental** — can run one script at a time and inspect results before the next
- **Reversible** — each script can be modified to a "preview" mode before applying

### Cons
- **Patch-on-patch risk** — if a script has a bug, it corrupts rows that were correct before
- **Fuel_type still semi-random** — within the valid options for a model (e.g. Swift can be Petrol or CNG), rows are still randomly assigned, so distribution may be unnatural
- **No row-level internal consistency guarantee** — a 2014 Honda City row might have been given CNG fuel (not offered until a later year) since scripts don't check year ranges
- **Historical inaccuracies remain** — older year rows may get fuel types the model didn't offer in that year (e.g. Swift CNG variant wasn't available in 2014)

### Estimated time
~30 minutes to write + run all 6 scripts.

---

## Option B — Regenerate Dataset From Scratch

### What it does
One master script (`generate_dataset.py`) with a complete per-model spec config. Generates 10,000 new rows where **every column in every row is internally consistent** — a row's fuel_type, transmission, engine_cc, mileage, price, and seats are all picked together from the same valid combo for that model.

### How it works

#### Step 1 — Define a model config
```python
MODEL_SPECS = {
    "Honda City": {
        "variants": [
            {
                "fuel_type": "Petrol",
                "transmission": ["Manual", "Automatic"],
                "engine_cc": 1497,
                "mileage_range": (17.4, 18.8),
                "price_range": (11_50_000, 16_00_000),
            },
            {
                "fuel_type": "CNG",
                "transmission": ["Manual"],
                "engine_cc": 1497,
                "mileage_range": (26.0, 27.0),
                "price_range": (13_00_000, 15_00_000),
            },
        ],
        "seats": 5,
        "years_available": range(2014, 2025),
        "service_cost_range": (8_000, 12_000),
    },
    "Kia EV6": {
        "variants": [
            {
                "fuel_type": "Electric",
                "transmission": None,    # single-speed, no gearbox label
                "engine_cc": None,       # no engine CC for EV
                "mileage_range": None,   # no kmpl, range in km/charge instead
                "price_range": (60_00_000, 65_90_000),
            },
        ],
        "seats": 5,
        "years_available": range(2022, 2025),
        "service_cost_range": (5_000, 8_000),
    },
    # ... all 50 models
}
```

#### Step 2 — Generate rows
```python
for _ in range(10_000):
    brand, model = weighted_random_model_pick()
    spec = MODEL_SPECS[model]
    variant = random.choice(spec["variants"])    # pick a valid variant
    year = random.choice(spec["years_available"])
    
    row = {
        "brand": brand,
        "model": model,
        "year": year,
        "fuel_type": variant["fuel_type"],
        "transmission": random.choice(variant["transmission"]) if variant["transmission"] else None,
        "engine_cc": variant["engine_cc"],
        "mileage": round(random.uniform(*variant["mileage_range"]), 1) if variant["mileage_range"] else None,
        "price": round(random.uniform(*variant["price_range"]), -3),
        "seats": spec["seats"],
        "service_cost": round(random.uniform(*spec["service_cost_range"]), -2),
    }
```

#### Step 3 — Load into DB
Truncate the `cars` table and re-insert. Then re-run `fetch_images_carwale.py` and `fetch_gallery.py` (they use brand+model+fuel_type, unaffected by row IDs changing).

### Pros
- **Zero impossible combinations** — every row is guaranteed valid by construction
- **Year-accurate** — EV6 rows only appear from 2022+, Rapid rows stop at 2022, etc.
- **Single source of truth** — one config file to update if specs change
- **Realistic distributions** — can weight variants by real-world sales mix (e.g. Swift Petrol is 80% of sales, CNG is 20%)
- **Extendable** — adding a new model means adding one block to `MODEL_SPECS`

### Cons
- **Image re-fetch required** — after truncate+reload, need to re-run `fetch_gallery.py` (takes ~15 min)
- **View counts reset to 0** — `view_count` and `compare_count` lost (not critical for a demo)
- **More upfront work** — need to research and fill in accurate specs for all 50 models (3–4 hours of research + coding)
- **Over-engineering risk** — if the project is only for a placement demo, the effort may not be visible to evaluators

---

## Option C — Use a Real Public Dataset (Kaggle / Open Data)

### What it does
Replace the synthetic CSV entirely with a real-world dataset scraped from Indian car platforms. No fix scripts, no generators — the data is already accurate because it came from live listings.

### Best sources found

| Dataset | Source | Rows | Key columns | Free? |
|---|---|---|---|---|
| **Vehicle Dataset from CarDekho** | [Kaggle](https://www.kaggle.com/datasets/nehalbirla/vehicle-dataset-from-cardekho) | ~8,000 | name, year, selling_price, km_driven, fuel, transmission, mileage, engine, seats | Yes |
| **All Cars in India — Price & Specs** | [Kaggle](https://www.kaggle.com/datasets/soumyadipghorai/all-cars-in-india-price-and-specifications) | ~300–500 | brand, model, price (ex-showroom), mileage, engine, fuel_type, seats | Yes |
| **Indian Car Market Dataset** | [Kaggle](https://www.kaggle.com/datasets/ak0212/indian-car-market-dataset) | Unknown | brand, model, fuel_type, mileage, engine, seats | Yes |
| **Teoalida India Car Database** | [teoalida.com](https://www.teoalida.com/cardatabase/india/) | 500+ variants | 56 columns — ARAI mileage, ex-showroom price, engine, fuel, transmission, dimensions, power | Paid |

### Recommended: CarDekho dataset

The CarDekho dataset is the best drop-in option. Every row is a real used car listing — fuel type, transmission, engine CC, mileage, and seats are scraped directly from cardekho.com, not randomized.

**Column mapping to AutoVerse schema:**

| CarDekho column | AutoVerse column | Notes |
|---|---|---|
| `name` (e.g. "Maruti Swift") | `brand` + `model` | Split on first word |
| `year` | `year` | Direct use |
| `fuel` | `fuel_type` | Rename only |
| `transmission` | `transmission` | Direct use |
| `engine` (e.g. "1197 CC") | `engine_cc` | Parse integer from string |
| `mileage` (e.g. "23.2 kmpl") | `mileage` | Parse float from string |
| `seats` | `seats` | Direct use |
| `selling_price` | `price` | Used car resale price — not ex-showroom |

**One-step import script:**
```python
import pandas as pd, re
df = pd.read_csv("cardekho.csv")
df[["brand", "model"]] = df["name"].str.extract(r"^(\S+)\s+(.+)$")
df["engine_cc"] = df["engine"].str.extract(r"(\d+)").astype(float)
df["mileage"]   = df["mileage"].str.extract(r"([\d.]+)").astype(float)
df.rename(columns={"fuel": "fuel_type", "selling_price": "price"}, inplace=True)
# load into DB...
```

### Pros
- **Zero synthetic data** — every spec is from a real listing
- **No fix scripts needed** — accuracy is guaranteed by the source
- **Fastest path** — download CSV, run import script, done in under an hour
- **Larger variety** — CarDekho has 30+ brands including less common ones

### Cons
- **Used cars, not new** — `price` is resale/selling price, not ex-showroom (₹ ranges are lower and vary by km driven)
- **Inconsistent brand naming** — "Maruti Suzuki", "Maruti", "MARUTI" all appear; needs cleaning
- **No gallery images** — still need to re-run `fetch_gallery.py` after import
- **Fewer rows than 10,000** — CarDekho dataset is ~8,000; may need deduplication
- **Discontinued models included** — older listings include cars no longer sold

### Alternative: "All Cars in India" for new car specs
If ex-showroom prices are important, use this dataset instead. It has ~300–500 rows of currently available new cars with accurate manufacturer specs. Too small on its own, but can be used as the spec config source for Option B's generator.

---

## Side-by-side Comparison

| Factor | Option A (Fix Scripts) | Option B (Regenerate) | Option C (Real Dataset) |
|---|---|---|---|
| Data accuracy | Good — column-level | Excellent — row-level | Excellent — real listings |
| Year-variant accuracy | No | Yes | Yes (real years) |
| Price accuracy | Ex-showroom (approximate) | Ex-showroom (researched) | Resale price (real but used) |
| Images preserved | Yes | No (re-fetch needed) | No (re-fetch needed) |
| View counts preserved | Yes | No | No |
| Time to implement | ~30 min | ~4–5 hours | ~1–2 hours |
| Risk of bugs | Medium | Low | Low (import + cleaning) |
| Long-term maintainability | Poor | Excellent | Good |
| Demo impact | Hard to tell | Hard to tell | Noticeable — no impossible combos |

---

## Recommendation

**For the placement demo this week → Option A**
Run `fix_fuel_types.py` first (most visible issue), then the others. Fastest path; images stay intact.

**For the best data quality with least effort → Option C (CarDekho dataset)**
Download the CSV from Kaggle, run a 20-line import script, done. Every spec is real. The only trade-off is resale prices instead of ex-showroom, which is acceptable for a demo.

**For a real product or portfolio piece → Option B**
The clean `MODEL_SPECS` config is the right engineering approach. It also makes a better story in an interview: "I built a spec-accurate generator instead of patching synthetic data."

---

## Accurate Specs Reference (50 Indian Models)

The table below contains the researched data that either fix scripts or the generator config will use. All prices are ex-showroom approximate as of 2024.

| Model | Real Fuel Types | Transmission | Seats | Engine CC | Mileage (kmpl) | Price Range (₹L) |
|---|---|---|---|---|---|---|
| Honda Amaze | Petrol, CNG | Manual, Automatic | 5 | 1199 | 18.6–25.5 | 7.5–11 |
| Honda City | Petrol, CNG | Manual, Automatic | 5 | 1497 | 17.4–27 | 11.5–16 |
| Honda Civic | Petrol | Manual, Automatic | 5 | 1498 | 16.5 | 17.5–20 |
| Honda Jazz | Petrol | Manual, Automatic | 5 | 1199 | 17.1 | 8–11 |
| Honda WR-V | Petrol | Manual, Automatic | 5 | 1199 | 16.5 | 9–12 |
| Hyundai Creta | Petrol, Diesel, Electric | Manual, Automatic | 5 | 1497/1497d/Electric | 16–21/21/510km | 11–20/20/18–23 |
| Hyundai Venue | Petrol, CNG | Manual, Automatic | 5 | 1197 | 17–22 | 7.5–13 |
| Hyundai Verna | Petrol | Manual, Automatic | 5 | 1497 | 20–21 | 10–17 |
| Hyundai i10 | Petrol, CNG | Manual, Automatic | 5 | 1197 | 20–24 | 5.7–8.6 |
| Hyundai i20 | Petrol | Manual, Automatic | 5 | 1197 | 19–21 | 7.5–12 |
| Kia Carens | Petrol, Diesel, CNG | Manual, Automatic | 6/7 | 1497/1493 | 15.4–20 | 10–19 |
| Kia Carnival | Diesel | Automatic | 7/8 | 2199 | 14.1 | 35–47 |
| Kia EV6 | Electric | None (single-speed) | 5 | None | None (528km) | 60–65.9 |
| Kia Seltos | Petrol, Diesel, CNG | Manual, Automatic | 5 | 1497/1493 | 16–21 | 10.9–20 |
| Kia Sonet | Petrol, Diesel, CNG | Manual, Automatic | 5 | 1197/1493 | 18–24 | 7.9–15.5 |
| Mahindra Bolero | Diesel | Manual | 7 | 1493 | 16.0 | 9.5–11.5 |
| Mahindra Scorpio | Petrol, Diesel | Manual, Automatic | 6/7 | 1997/2184 | 14–17 | 13.5–24 |
| Mahindra Thar | Petrol, Diesel | Manual, Automatic | 4 | 1997/2184 | 15.2–16.5 | 14–17.6 |
| Mahindra XUV300 | Petrol, Diesel | Manual, Automatic | 5 | 1197/1497 | 17–20 | 8–16 |
| Mahindra XUV700 | Petrol, Diesel | Manual, Automatic | 5/7 | 1997/2184 | 14.9–16.3 | 13.5–26.5 |
| Maruti Baleno | Petrol, CNG | Manual, Automatic | 5 | 1197 | 19–30.6 | 6.6–10 |
| Maruti Dzire | Petrol, CNG | Manual, Automatic | 5 | 1197 | 19–31.6 | 6.8–9.7 |
| Maruti Ertiga | Petrol, CNG | Manual, Automatic | 7 | 1462 | 19.3–26.1 | 8.7–13.5 |
| Maruti Swift | Petrol, CNG | Manual, Automatic | 5 | 1197 | 22–32.7 | 6.5–9.5 |
| Maruti WagonR | Petrol, CNG | Manual, Automatic | 5 | 1197 | 22–34.0 | 5.5–7.5 |
| Renault Duster | Petrol | Manual, Automatic | 5 | 1330 | 15.0 | 10.5–14.5 |
| Renault Kiger | Petrol | Manual, Automatic | 5 | 999 | 18–22 | 6–11 |
| Renault Kwid | Petrol | Manual | 5 | 799/999 | 22–24 | 4.7–6.5 |
| Renault Lodgy | Diesel | Manual | 7 | 1461 | 20.5 | 10–13 |
| Renault Triber | Petrol, CNG | Manual, Automatic | 7 | 999 | 19–20 | 6.3–9 |
| Skoda Kushaq | Petrol | Manual, Automatic | 5 | 999/1498 | 17–21 | 12.5–20 |
| Skoda Octavia | Petrol | Automatic | 5 | 1984 | 15.1 | 26–30 |
| Skoda Rapid | Petrol | Manual, Automatic | 5 | 999 | 18.97 | 10.5–16.5 |
| Skoda Slavia | Petrol | Manual, Automatic | 5 | 999/1498 | 16–21 | 11.5–19 |
| Skoda Superb | Petrol | Automatic | 5 | 1984 | 14.9 | 35–41 |
| Tata Altroz | Petrol, Diesel, CNG | Manual | 5 | 1199/1497 | 19.5–25 | 6.6–11 |
| Tata Harrier | Diesel | Manual, Automatic | 5 | 1956 | 14.6–16.3 | 15.5–26 |
| Tata Nexon | Petrol, Diesel, Electric | Manual, Automatic | 5 | 1199/1497/Electric | 17–24/None | 8–15.5/14.5–17 |
| Tata Punch | Petrol, CNG, Electric | Manual, Automatic | 5 | 1199/Electric | 18.8–26.9/None | 6–10/10–14 |
| Tata Tiago | Petrol, CNG | Manual, Automatic | 5 | 1199 | 19.8–26.5 | 5.6–9 |
| Toyota Camry | Petrol (Hybrid) | Automatic | 5 | 2487 | 19.16 | 46–50 |
| Toyota Fortuner | Petrol, Diesel | Manual, Automatic | 7 | 2694/2755 | 10–13 | 33–52 |
| Toyota Glanza | Petrol, CNG | Manual, Automatic | 5 | 1197 | 22–30.6 | 6.7–10 |
| Toyota Innova | Petrol, Diesel | Manual, Automatic | 7/8 | 1987/2393 | 10–13 | 19–26 |
| Toyota Urban Cruiser | Petrol, CNG | Manual, Automatic | 5 | 1462 | 19.4–26 | 11–19 |
| Volkswagen Polo | Petrol | Manual, Automatic | 5 | 999 | 18.8 | 9–12 |
| Volkswagen Taigun | Petrol | Manual, Automatic | 5 | 999/1498 | 17–21 | 12–20 |
| Volkswagen Tiguan | Petrol | Automatic | 5/7 | 1984 | 14.8 | 36–43 |
| Volkswagen Vento | Petrol | Manual, Automatic | 5 | 999 | 17.7 | 11–14 |
| Volkswagen Virtus | Petrol | Manual, Automatic | 5 | 999/1498 | 17–21 | 12–20 |

> Sources: CarWale, CarDekho, manufacturer press releases (as of 2024). Prices are ex-showroom approximate.
