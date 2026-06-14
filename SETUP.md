# AutoVerse — Project Setup Guide

---

## Requirements

| Tool | Minimum version |
|---|---|
| Python | 3.9+ |
| Node.js | 18+ |
| npm | 9+ |

---

## Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
```

Install dependencies:
```bash
pip install fastapi==0.128.8 uvicorn[standard]==0.34.0 sqlalchemy==2.0.36 \
    pydantic==2.10.6 pydantic-settings==2.7.1 python-dotenv==1.1.0 requests
```

If your Python is 3.9:
```bash
pip install eval_type_backport
```

Create `backend/.env`:
```
DATABASE_URL=sqlite:///./autoverse.db
```

> **Windows with MSSQL:** See `LOCAL_DEV.md` for the correct connection string and pip command.

---

## Load Data (run once)

```bash
python ingest.py
```

Loads `car_dataset_india.csv` (10,000 cars) into the database.

---

## Fetch Car Images (run once)

```bash
python pipeline/fetch_images_carwale.py
```

Scrapes showroom-quality images from CarWale CDN (aeplcdn.com) for each unique
car model — 1056×594 exterior photos, same source used by CarWale listings.
Takes ~2 minutes for 50 models. No API key needed.

> **Note on image coverage:** The dataset has 10,000 rows but only 50 unique
> brand+model combinations. The same model repeats across rows with different
> year/fuel/transmission variants (e.g. 200 rows of "Honda City" across different
> years). The script fetches one image per unique model and applies it to every
> car row sharing that model — so all 10,000 cars get an image, but there are
> only 50 distinct photos. Truly unique per-variant images would require a paid
> source like CarWale or CarDekho.

---

## Start Backend

```bash
uvicorn app.main:app --reload --port 8000
```

API runs at `http://localhost:8000`
Interactive docs at `http://localhost:8000/docs`

---

## Frontend

```bash
cd frontend
npm install
npm run dev
```

App runs at `http://localhost:5173`

---

## Full Startup Sequence (macOS)

```bash
# Terminal 1 — Backend
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend
npm run dev
```

---

## First-Time Setup Sequence (macOS, fresh clone)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install fastapi==0.128.8 uvicorn[standard]==0.34.0 sqlalchemy==2.0.36 \
    pydantic==2.10.6 pydantic-settings==2.7.1 python-dotenv==1.1.0 requests
echo "DATABASE_URL=sqlite:///./autoverse.db" > .env
python ingest.py
python pipeline/fetch_images_carwale.py
uvicorn app.main:app --reload --port 8000 &

cd ../frontend
npm install
npm run dev
```

---

## Project Structure

```
Auto-Verse/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app entry point
│   │   ├── database.py          # SQLAlchemy engine + session
│   │   ├── models/car.py        # Brand + Car ORM models
│   │   ├── schemas/car.py       # Pydantic response schemas
│   │   └── routers/
│   │       ├── cars.py          # /cars endpoints + /compare
│   │       └── calculators.py   # EMI / cost calculators
│   ├── pipeline/
│   │   └── fetch_images.py      # Wikipedia image fetcher (run once)
│   ├── ingest.py                # CSV → database loader (run once)
│   ├── car_dataset_india.csv    # Source dataset (10,000 cars)
│   └── requirements.txt
│
└── frontend/
    └── src/
        ├── api/cars.js          # Axios API calls
        ├── components/
        │   ├── CarCard.jsx
        │   ├── CompareBar.jsx
        │   └── Navbar.jsx
        ├── context/
        │   └── CompareContext.jsx
        ├── pages/
        │   ├── Home.jsx
        │   ├── Cars.jsx
        │   ├── CarDetail.jsx
        │   └── Compare.jsx
        └── utils/
            ├── brandImages.js   # Brand-level fallback images
            └── formatCurrency.js
```

---

## Features

- Browse 10,000 Indian cars with filters (brand, fuel, transmission, seats, price)
- Per-model Wikipedia images on every car card and detail page
- Side-by-side compare up to 3 cars with colour-coded spec comparison
- EMI and ownership cost calculators
- Compare bar fixed at bottom — persists across pages via localStorage
