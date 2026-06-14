# Solutions for Missing Car Images (AutoVerse Project)

**Context:** The dataset contains 10,000 car records but lacks image URLs. As a college placement project with zero budget, enterprise APIs or manual downloading are not feasible. Below are three practical, realistic solutions using the existing React + FastAPI + MSSQL stack.

---

## Solution 1: The Automated Python Scraper (Recommended)
Instead of finding images manually, write a Python script that acts as an automated bot to search the web for the car, grab the first image URL, and save it.

### How to implement it:
1. **Install the library:** Use the free DuckDuckGo search library (`pip install duckduckgo-search`).
2. **Query the Database:** Write a script that queries the `cars` table to get a list of unique `Brand` and `Model` combinations. 
3. **Automate the Search:** Loop through the list. For each car, run a search query like: `f"{brand} {model} car high resolution"`.
4. **Extract & Save:** Extract the URL of the first image result.
5. **Cloudinary Integration:** To prevent broken hotlinks, download the image temporarily in Python, upload it to Cloudinary via their API, and save the permanent Cloudinary URL to your `car_images` table.

### Issues:
- **Rate limiting:** DuckDuckGo blocks aggressive scraping — hits limits after ~100–200 requests. Need delays between queries, making 10,000 records take hours.
- **Poor image relevance:** Search results return news thumbnails, people posing with cars, logos, or wrong variants. You have no control over what the first result is.
- **Permanent wrong images:** If a bad URL gets saved to the database, every future visitor sees the wrong image — worse than a placeholder.
- **Cloudinary complexity:** Adds an extra service dependency just to avoid hotlink issues.

---

## Solution 2: The "Lazy Load" / On-Demand Fetching
If scraping 10,000 images upfront takes too much time or hits rate limits, fetch them on the fly when a user views a car.

### How to implement it:
1. When a user navigates to `/cars/:id` on the React frontend, the FastAPI backend checks the database.
2. If `image_url` is `NULL`, the backend immediately returns the car data with a placeholder image URL so the user isn't kept waiting.
3. In the background (using FastAPI's `BackgroundTasks`), the server runs the DuckDuckGo search, grabs the image, and saves it to the database.
4. The next time *anyone* views that car, the image is already permanently in the database.

### Issues:
- **Bad first impression:** Every car shows a placeholder on its first view — especially painful during a placement demo where reviewers are clicking through cars for the first time.
- **Inherits DDG problems:** Same relevance and rate-limit issues as Solution 1. Wrong images still get permanently saved.
- **Race condition:** If two users open the same car simultaneously, two background searches fire for the same record.
- **Silent failures:** `BackgroundTasks` is fire-and-forget — if the search fails, you never know and the car stays imageless forever.

---

## Solution 3: The Brand-Level UI Fallback (The Quick Fix)
Even with scripts, some searches will fail. A rock-solid UI fallback ensures the frontend never looks broken.

### How to implement it:
1. Download high-quality logos for the 30–50 unique car brands in the dataset (Honda, Hyundai, Tata, etc.).
2. Upload these to the React `public/` folder or Cloudinary.
3. In the React `CarCard.jsx` component, add conditional rendering. If the car has no image, render a clean card with the Brand Logo centered in the image frame.

**React Fallback Example:**
```jsx
<div className="w-full h-48 bg-gray-100 flex items-center justify-center">
  {car.image_url ? (
    <img src={car.image_url} alt={car.model} className="object-cover" />
  ) : (
    <img src={`/logos/${car.brand.toLowerCase()}.png`} className="w-24 opacity-50" />
  )}
</div>
```

---

## Solution 4: Wikipedia API (Reliable, No Rate Limits)
Instead of a generic web search, query Wikipedia directly. Every major car model has a dedicated Wikipedia page whose main image is always the car itself — no noise, no wrong results.

### How to implement it:
1. Get all unique `Brand + Model` combinations from the database (~150 combos, not 10,000 rows).
2. For each combo, call the Wikipedia API:
```python
import requests

def get_car_image(brand, model):
    r = requests.get("https://en.wikipedia.org/w/api.php", params={
        "action": "query",
        "titles": f"{brand} {model}",
        "prop": "pageimages",
        "format": "json",
        "pithumbsize": 600
    })
    pages = r.json()["query"]["pages"]
    page = next(iter(pages.values()))
    return page.get("thumbnail", {}).get("source")
```
3. Save the returned URL to the database — reuse it for all variants of that model (e.g. all trims/years of "Honda City").
4. Use Solution 3's brand-level fallback for any model Wikipedia doesn't cover.

### Why this is better:
- **No rate limiting** — Wikipedia read APIs are open and free with no key required.
- **Correct images guaranteed** — Wikipedia's page image for "Honda City" is always the Honda City, not a random search result.
- **Permanent URLs** — images are hosted on `upload.wikimedia.org`, they don't break.
- **Only ~150 API calls** — one per unique model, not one per car row.

### Limitation:
Wikipedia covers popular models well. Obscure variants won't have their own page, but the base model image (e.g. "Toyota Innova" for a 2019 CNG variant) is still accurate enough for a demo.

---

## Known Issues with Current Implementation

### Issue 1 — Discontinued models have no gallery
6 models are delisted from CarWale (Honda Jazz, Honda Civic, Honda WR-V, Renault Lodgy, Skoda Superb, Skoda Octavia, Skoda Rapid). Their gallery pages either redirect or use JavaScript rendering that the scraper can't parse. These fall back to a single showroom image. Kia EV6 is also affected (JS-rendered gallery).

**Fix:** Manually source 5 images for each discontinued model from press archives or Wikimedia Commons and hardcode their gallery URLs in the pipeline script.

---

### Issue 2 — Gallery images are not parameter-accurate
The current scraper fetches one set of images per `brand + model`, shared across all variants regardless of fuel type, year, or transmission. This means:
- A **2019 Honda City** and a **2023 Honda City** show the same photo even though they are different generations.
- A **Tata Nexon (Petrol)** and a **Tata Nexon EV (Electric)** show the same image even though they look visually different.

**Root cause — synthetic dataset:** The dataset assigns fuel types (including Electric) randomly across all models. In reality, models like Maruti Suzuki Swift, Renault Lodgy, and Honda Jazz have no Electric variant. Because the data is synthetic, fetching truly accurate per-variant images is not always possible.

**What can be fixed:**
- For models where an EV variant genuinely exists (Tata Nexon EV, Hyundai Creta Electric, Tata Punch EV), fetch a separate EV-specific gallery from CarWale's EV model page and serve it when `fuel_type = Electric`.
- For year accuracy, map year ranges to CarWale generation-specific slugs (e.g. Honda City pre-2020 vs 2020+ facelift).

**Current fix implemented:** The scraper now fetches galleries per `brand + model + fuel_type` combination (200 unique combos). Models with real EV variants use the EV-specific CarWale page (`nexon-ev`, `creta-electric`, `punch-ev`). Models with a synthetic Electric label that have no real EV fall back to the standard model gallery.

### Issue 3 — Year-generation images not automatable
The dataset spans 2014–2024. A 2015 Hyundai Creta and a 2022 Hyundai Creta are visually different cars (different generation). The current scraper always shows the current generation image regardless of the car's year.

**Why this can't be fully automated:**
- CarWale archives old generation pages as static HTML with no lazy-loaded images — the scraper returns 0 results for year-range slugs like `/creta-2015/`
- Wikipedia has generation-specific articles (e.g. "Hyundai Creta (GS)") but none of them have `pageimages` set — the REST summary API returns no thumbnail
- No free structured API exists that maps car model + year → image

**What can be done:**
- Manually curate image URLs for ~10 major models that had full redesigns in this period (Creta, i20, Swift, Baleno, City, Seltos, Nexon, Thar, Altroz, Venue)
- Add a "Representative image — actual appearance may vary by year" label on the detail page for cars where year < generation_cutoff
- This is a known limitation of the synthetic dataset; real-world car platforms (CarWale, CarDekho) pay for licensed image databases keyed by exact variant

**UI fix applied:** Car detail page shows a "Representative image" badge when the car's year is older than the current generation's launch year.

### Issue 4 — Seat count images not differentiable (synthetic data)
Every model in the dataset has all four seat variants [4, 5, 6, 7] — assigned randomly, not based on real configurations. In reality, a Honda Amaze is only a 5-seater sedan and a Mahindra Thar is only a 4-seater — they never come in 6 or 7-seat variants.

**Why seat-specific images can't be implemented:**
- The data doesn't reflect real configurations — a Honda Amaze is only ever a 5-seater sedan, yet the dataset contains Honda Amaze rows with 4, 6, and 7 seats. A Mahindra Thar seats 4 people, yet the dataset has Thar rows with 5, 6, and 7 seats. Serving a "7-seater Honda Amaze" or "6-seater Mahindra Thar" image is impossible because those vehicles don't exist.
- Even for models where multiple seat counts are real (e.g. Mahindra XUV700 in 5 and 7-seater), CarWale does not use seat count in its URL structure, so scraping per-seat galleries isn't possible

**What would be needed in a real dataset:**
- Realistic seat counts per model (5-seater sedans, 7-seater SUVs, 4-seater sports cars)
- Interior gallery images showing the correct row configuration
- This is a dataset quality problem, not an image sourcing problem

---

## Dataset Quality Issues (Beyond Images)

The `car_dataset_india.csv` is fully synthetic — all columns were independently randomized with no model-specific constraints. Every issue below is a data quality problem, not an application bug.

---

### Issue 5 — Fuel types randomized across all models

Every model in the dataset has all four fuel types: CNG, Diesel, Electric, Petrol. Real-world examples of impossible combinations:

| Car | Dataset says | Reality |
|---|---|---|
| Kia EV6 | Petrol, Diesel, CNG, Electric | Electric only |
| Mahindra Thar | CNG, Diesel, Electric, Petrol | Diesel and Petrol only |
| Maruti Suzuki Swift | CNG, Diesel, Electric, Petrol | Petrol and CNG only (no diesel in India) |
| Kia Carnival | CNG, Diesel, Electric, Petrol | Diesel only (India-spec) |

**Fix:** Correction script mapping each model to its real fuel type options, updating all rows accordingly.

---

### Issue 6 — Transmission randomized across all models

Every model has both Automatic and Manual variants regardless of whether that is mechanically possible:

| Car | Dataset says | Reality |
|---|---|---|
| Kia EV6 | Automatic and Manual | No gearbox (electric, single-speed) |
| Kia Carnival | Automatic and Manual | Automatic only |
| Maruti Suzuki WagonR | Automatic and Manual | Petrol AMT / CNG Manual only |

**Fix:** Correction script mapping each model to its real transmission options.

---

### Issue 7 — Price range identical for all models (₹4L – ₹35L)

Every model shares the same price range, making a budget hatchback appear as expensive as a premium SUV:

| Car | Dataset range | Real price range |
|---|---|---|
| Renault Kwid | ₹4.5L – ₹35L | ₹4.7L – ₹6.5L |
| Toyota Camry | ₹4.4L – ₹34.8L | ₹46L – ₹50L |
| Toyota Fortuner | ₹4L – ₹35L | ₹33L – ₹50L |
| Hyundai i10 | ₹4.1L – ₹34.6L | ₹5.7L – ₹8.6L |

**Fix:** Correction script setting realistic price ranges per model and re-randomizing within those bounds.

---

### Issue 8 — Mileage range identical for all models (10–30 kmpl)

Every model — including electric vehicles — shares the same mileage range:

| Car | Dataset says | Reality |
|---|---|---|
| Kia EV6 | 10–30 kmpl | Electric — no kmpl, range is ~500 km/charge |
| Toyota Fortuner | Up to 30 kmpl | 10–12 kmpl (heavy diesel SUV) |
| Renault Kwid | As low as 10 kmpl | 22–24 kmpl (lightweight petrol) |
| Maruti Suzuki Swift | Up to 30 kmpl | 22–25 kmpl |

**Fix:** Correction script with realistic mileage ranges per model. Electric vehicles should show `NULL` for mileage (kmpl doesn't apply) or a separate range field.

---

### Issue 9 — Engine CC randomized (800–2500cc for every model)

Every model shares the same engine CC range regardless of actual engine options:

| Car | Dataset says | Reality |
|---|---|---|
| Kia EV6 | 800–2500 cc | Electric — no engine CC |
| Toyota Fortuner | Up to 2500 cc | 2755cc diesel only |
| Renault Kwid | Up to 2500 cc | 800cc or 1000cc only |
| Maruti Suzuki Swift | Up to 2500 cc | 1197cc petrol only |

**Fix:** Correction script setting exact engine CC values per model+fuel_type combination. Electric variants should have `NULL` engine CC.

---

### Root Cause

All numerical columns (price, mileage, engine_cc, service_cost) were generated using `random.uniform(min, max)` with the same global range for every row. All categorical columns (fuel_type, transmission, seats) were generated using `random.choice([all_options])` without any per-model filtering. There is no correlation between columns within the same row — a row can have a 2500cc engine with 30 kmpl mileage, which is physically impossible.

**Correction scripts to build:** `fix_seats.py` (ready), `fix_fuel_types.py`, `fix_transmissions.py`, `fix_prices.py`, `fix_mileage.py`, `fix_engine_cc.py`

---

## Strategy for the Placement Drive
Interviewers do not expect a flawless database of 10,000 proprietary images. 
By using **Solution 4** (CarWale CDN) for per-model galleries and **Solution 3** as a brand-level fallback for anything not covered, you get clean, showroom-quality images with zero cost — and you demonstrate pragmatic engineering choices, which is a green flag for hiring managers.
