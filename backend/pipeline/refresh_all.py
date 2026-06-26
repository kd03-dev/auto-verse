"""
Fetches latest car data from CarDekho and updates the database.

Each model page is fetched ONCE and all attributes are extracted in a single pass:
  - Price        (ex-showroom starting price)
  - Mileage      (ARAI min/max range)
  - Fuel types   (available variants)
  - Transmission (available gearbox options)

Optimisations:
  - 41 HTTP requests total (vs 164 across 4 separate scripts)
  - 5 concurrent workers
  - requests.Session with connection pooling
  - Single DB transaction for all updates
  - Single cache file

Run manually:
    python pipeline/refresh_all.py

Force refresh (ignore cache):
    python pipeline/refresh_all.py --force

Schedule via cron:
    # Prices — daily at 2 AM
    0 2 * * * cd /path/to/Auto-Verse/backend && venv/bin/python pipeline/refresh_all.py >> logs/refresh.log 2>&1
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime

import requests

sys.path.insert(0, ".")
from app.database import SessionLocal
from app.models.car import Car

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Config ─────────────────────────────────────────────────────────────────────
WORKERS          = 5
DELAY            = 0.5
PRICE_THRESHOLD  = 0.03   # skip price update if change < 3%
CACHE_FILE       = "pipeline/.last_refresh.json"
MIN_REFRESH_HRS  = 20     # skip if refreshed within this window

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
}

# ── Model → CarDekho URL ────────────────────────────────────────────────────────
# None = discontinued or EV — skip fetch, keep existing values
MODEL_URLS: dict[str, str | None] = {
    # Honda
    "Amaze":         "https://www.cardekho.com/honda/amaze",
    "City":          "https://www.cardekho.com/honda/city",
    "Civic":         None,
    "Jazz":          "https://www.cardekho.com/honda/jazz",
    "WR-V":          None,
    # Hyundai
    "Creta":         "https://www.cardekho.com/hyundai/creta",
    "Venue":         "https://www.cardekho.com/hyundai/venue",
    "Verna":         "https://www.cardekho.com/hyundai/verna",
    "i10":           "https://www.cardekho.com/hyundai/grand-i10-nios",
    "i20":           "https://www.cardekho.com/hyundai/i20",
    # Kia
    "Seltos":        "https://www.cardekho.com/kia/seltos",
    "Sonet":         "https://www.cardekho.com/kia/sonet",
    "Carens":        "https://www.cardekho.com/kia/carens",
    "Carnival":      "https://www.cardekho.com/kia/carnival",
    "EV6":           None,
    # Mahindra
    "Bolero":        "https://www.cardekho.com/mahindra/bolero",
    "Scorpio":       "https://www.cardekho.com/mahindra/scorpio-n",
    "Thar":          "https://www.cardekho.com/mahindra/thar",
    "XUV300":        "https://www.cardekho.com/mahindra/xuv-3xo",
    "XUV700":        "https://www.cardekho.com/mahindra/xuv700",
    # Maruti Suzuki
    "Swift":         "https://www.cardekho.com/maruti-suzuki/swift",
    "Baleno":        "https://www.cardekho.com/maruti-suzuki/baleno",
    "Dzire":         "https://www.cardekho.com/maruti-suzuki/dzire",
    "WagonR":        "https://www.cardekho.com/maruti-suzuki/wagon-r",
    "Ertiga":        "https://www.cardekho.com/maruti-suzuki/ertiga",
    # Renault
    "Kwid":          "https://www.cardekho.com/renault/kwid",
    "Triber":        "https://www.cardekho.com/renault/triber",
    "Kiger":         "https://www.cardekho.com/renault/kiger",
    "Duster":        "https://www.cardekho.com/renault/duster",
    "Lodgy":         None,
    # Skoda
    "Kushaq":        "https://www.cardekho.com/skoda/kushaq",
    "Slavia":        "https://www.cardekho.com/skoda/slavia",
    "Rapid":         None,
    "Octavia":       "https://www.cardekho.com/skoda/octavia",
    "Superb":        None,
    # Tata
    "Tiago":         "https://www.cardekho.com/tata/tiago",
    "Altroz":        "https://www.cardekho.com/tata/altroz",
    "Punch":         "https://www.cardekho.com/tata/punch",
    "Nexon":         "https://www.cardekho.com/tata/nexon",
    "Harrier":       "https://www.cardekho.com/tata/harrier",
    # Toyota
    "Fortuner":      "https://www.cardekho.com/toyota/fortuner",
    "Innova":        "https://www.cardekho.com/toyota/innova-hycross",
    "Glanza":        "https://www.cardekho.com/toyota/glanza",
    "Urban Cruiser": "https://www.cardekho.com/toyota/urban-cruiser-hyryder",
    "Camry":         "https://www.cardekho.com/toyota/camry",
    # Volkswagen
    "Tiguan":        "https://www.cardekho.com/volkswagen/tiguan",
    "Taigun":        "https://www.cardekho.com/volkswagen/taigun",
    "Virtus":        "https://www.cardekho.com/volkswagen/virtus",
    "Polo":          None,
    "Vento":         None,
}

# ── Regex patterns ─────────────────────────────────────────────────────────────
_META_RE  = re.compile(r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', re.IGNORECASE | re.DOTALL)
_TITLE_RE = re.compile(r'<title>(.*?)</title>', re.IGNORECASE | re.DOTALL)
_LAKH_RE  = re.compile(r'₹?\s*([\d]+(?:\.[\d]{1,2})?)\s*[Ll]akh')
_MIN_RE   = re.compile(r'"min_mileage[_new]*"\s*:\s*([\d.]+)')
_MAX_RE   = re.compile(r'"max_mileage[_new]*"\s*:\s*([\d.]+)')
_FUEL_MAP = {"petrol": "Petrol", "diesel": "Diesel", "cng": "CNG", "electric": "Electric", "ev": "Electric"}


# ── Parsed result for one model ────────────────────────────────────────────────
@dataclass
class ModelData:
    price:         tuple[int, int] | None       = None   # (min, max) in ₹
    mileage:       tuple[float, float] | None   = None   # (min, max) kmpl
    fuel_types:    set[str]                     = field(default_factory=set)
    transmissions: set[str]                     = field(default_factory=set)


# ── Extraction helpers ─────────────────────────────────────────────────────────

def lakh_to_rupees(v: float) -> int:
    return round(v * 100_000 / 1_000) * 1_000


def extract_price(html: str) -> tuple[int, int] | None:
    for pattern in (_META_RE, _TITLE_RE):
        m = pattern.search(html)
        if not m:
            continue
        matches = _LAKH_RE.findall(m.group(1))
        if not matches:
            continue
        prices = sorted(set(float(x) for x in matches))
        lo, hi = lakh_to_rupees(prices[0]), lakh_to_rupees(prices[-1])
        if lo >= 300_000:
            return lo, hi
    return None


def extract_mileage(html: str) -> tuple[float, float] | None:
    mins = _MIN_RE.findall(html)
    maxs = _MAX_RE.findall(html)
    if not mins or not maxs:
        return None
    lo, hi = float(mins[0]), float(maxs[0])
    if 5 <= lo <= 50 and 5 <= hi <= 50:
        return lo, hi
    return None


def extract_fuel_types(html: str) -> set[str]:
    raw = re.findall(r'"fuel"\s*:\s*"([^"]{2,25})"', html)
    fuels: set[str] = set()
    for val in raw:
        for key, norm in _FUEL_MAP.items():
            if key in val.lower():
                fuels.add(norm)
    return fuels


def extract_transmissions(html: str) -> set[str]:
    raw = re.findall(r'"transmissionType"\s*:\s*"([^"]{2,60})"', html)
    trans: set[str] = set()
    for val in raw:
        vl = val.lower()
        if "manual" in vl:    trans.add("Manual")
        if "automatic" in vl: trans.add("Automatic")
    return trans


# ── Single fetch — extracts ALL attributes in one pass ─────────────────────────

def fetch_model(session: requests.Session, model: str, url: str) -> tuple[str, ModelData | None]:
    try:
        r = session.get(url, timeout=15)
        time.sleep(DELAY)
        if r.status_code != 200:
            log.warning(f"  {model}: HTTP {r.status_code}")
            return model, None

        html = r.text
        data = ModelData(
            price         = extract_price(html),
            mileage       = extract_mileage(html),
            fuel_types    = extract_fuel_types(html),
            transmissions = extract_transmissions(html),
        )
        return model, data
    except requests.RequestException as e:
        log.warning(f"  {model}: {e}")
        return model, None


# ── Cache helpers ──────────────────────────────────────────────────────────────

def last_run_hours_ago() -> float:
    if not os.path.exists(CACHE_FILE):
        return float("inf")
    try:
        with open(CACHE_FILE) as f:
            ts = json.load(f).get("last_run", "")
        return (datetime.now() - datetime.fromisoformat(ts)).total_seconds() / 3600
    except Exception:
        return float("inf")


def save_last_run():
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w") as f:
        json.dump({"last_run": datetime.now().isoformat()}, f)


# ── DB update ──────────────────────────────────────────────────────────────────

def apply_updates(results: dict[str, ModelData | None]):
    from sqlalchemy import func

    db = SessionLocal()
    try:
        price_updated = mileage_updated = fuel_fixed = trans_fixed = failed = 0

        # Null mileage for all Electric rows first
        for c in db.query(Car).filter(Car.fuel_type == "Electric").all():
            c.mileage = None

        for model, data in results.items():
            if data is None:
                failed += 1
                continue

            cars = db.query(Car).filter(Car.model == model).all()
            if not cars:
                continue

            fuel_types_in_model = {c.fuel_type for c in cars if c.fuel_type}

            for car in cars:

                # ── Price ──────────────────────────────────────────────────
                if data.price:
                    lo, hi = data.price
                    row     = db.query(func.min(Car.price), func.max(Car.price)).filter(Car.model == model).one()
                    old_mid = (float(row[0] or 0) + float(row[1] or 0)) / 2
                    new_mid = (lo + hi) / 2
                    change  = abs(new_mid - old_mid) / old_mid if old_mid > 0 else 1.0
                    if change >= PRICE_THRESHOLD:
                        car.price = round(random.uniform(lo, hi) / 1_000) * 1_000
                        price_updated += 1

                # ── Mileage ────────────────────────────────────────────────
                if data.mileage and car.fuel_type != "Electric":
                    lo, hi = data.mileage
                    span    = hi - lo
                    multi   = len(fuel_types_in_model - {"Electric"}) > 1
                    if not multi:
                        car.mileage = round(random.uniform(lo, hi), 1)
                    elif car.fuel_type == "Petrol":
                        car.mileage = round(random.uniform(lo, lo + span * 0.5), 1)
                    elif car.fuel_type in ("Diesel", "CNG"):
                        car.mileage = round(random.uniform(hi - span * 0.5, hi), 1)
                    mileage_updated += 1

                # ── Fuel type ──────────────────────────────────────────────
                if data.fuel_types and car.fuel_type != "Electric":
                    valid = data.fuel_types - {"Electric"}
                    if valid and car.fuel_type not in data.fuel_types:
                        car.fuel_type = random.choice(sorted(valid))
                        fuel_fixed += 1

                # ── Transmission ───────────────────────────────────────────
                if car.fuel_type == "Electric":
                    car.transmission = "Automatic"
                elif data.transmissions and car.transmission not in data.transmissions:
                    car.transmission = random.choice(sorted(data.transmissions))
                    trans_fixed += 1

        db.commit()
        return price_updated, mileage_updated, fuel_fixed, trans_fixed, failed

    finally:
        db.close()


# ── Main ───────────────────────────────────────────────────────────────────────

def main(force: bool = False):
    hrs = last_run_hours_ago()
    if not force and hrs < MIN_REFRESH_HRS:
        log.info(f"Last refresh was {hrs:.1f}h ago (< {MIN_REFRESH_HRS}h). Use --force to override.")
        return

    log.info("=" * 60)
    log.info(f"Refresh started — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log.info("=" * 60)

    t0 = time.time()
    active = {m: u for m, u in MODEL_URLS.items() if u is not None}

    log.info(f"Fetching {len(active)} models ({WORKERS} workers, 1 request per model) …")

    results: dict[str, ModelData | None] = {}

    with requests.Session() as session:
        session.headers.update(HEADERS)
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = {pool.submit(fetch_model, session, m, u): m for m, u in active.items()}
            for future in as_completed(futures):
                model, data = future.result()
                results[model] = data
                if data:
                    p  = f"₹{data.price[0]/100000:.2f}L"     if data.price    else "—"
                    mi = f"{data.mileage[0]}–{data.mileage[1]} kmpl" if data.mileage else "—"
                    fu = "/".join(sorted(data.fuel_types))    if data.fuel_types    else "—"
                    tr = "/".join(sorted(data.transmissions)) if data.transmissions else "—"
                    log.info(f"  OK  {model:<16} price={p:<10} mileage={mi:<18} fuel={fu:<22} trans={tr}")
                else:
                    log.warning(f"  FAIL {model}")

    price_u, mil_u, fuel_f, trans_f, failed = apply_updates(results)

    elapsed = time.time() - t0
    log.info("-" * 60)
    log.info(
        f"Done in {elapsed:.1f}s.  "
        f"Prices: {price_u} rows  |  Mileage: {mil_u} rows  |  "
        f"Fuel fixed: {fuel_f}  |  Trans fixed: {trans_f}  |  Failed: {failed}"
    )
    log.info("=" * 60)
    save_last_run()


if __name__ == "__main__":
    force = "--force" in sys.argv
    main(force=force)
