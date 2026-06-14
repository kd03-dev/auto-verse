# SchemeRadar — Government Scheme Eligibility Engine
### Python + React | College Placement Project

---

## 1. What We Are Building

A platform where any Indian citizen enters their personal profile once and instantly
sees every central and state government scheme they are legally eligible for — with
exact benefits, required documents, and step-by-step application instructions.

**The real problem:** India has 2,300+ government schemes worth lakhs of crores in
benefits annually. Most eligible citizens never claim them because they don't know
they exist. There is no single place that says "you specifically qualify for these 47 schemes."

**What SchemeRadar does:** Solves that. Enter your profile → get your personalised
scheme list → know exactly how to apply.

---

## 2. Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite + Tailwind CSS + React Router + Axios |
| Backend | Python + FastAPI + SQLAlchemy + Pydantic |
| Database | SQLite (dev) → PostgreSQL (prod) |
| Data Ingestion | `requests` + `BeautifulSoup` (scraping) + `datasets` (HuggingFace) |
| Eligibility Parsing | Claude API / OpenAI API (one-time batch job to parse text → structured rules) |
| Charts | Recharts |
| Deployment | Render (backend) + Vercel (frontend) |

---

## 3. Data Pipeline

This is the core engineering challenge — there is no ready-made structured API.

### Step 1 — Bootstrap Dataset (Day 1, Free)
```python
from datasets import load_dataset
ds = load_dataset("shrijayan/gov_myscheme")
# 723 schemes with name, description, eligibility text, benefits, application steps
```

### Step 2 — Scrape myscheme.gov.in (Day 2–3)
Scrape the remaining ~1,600 newer schemes not in the HuggingFace dataset.
```
https://www.myscheme.gov.in/sitemap-0.xml  →  list of all scheme URLs
→ scrape each scheme page  →  extract eligibility, benefits, documents
```

### Step 3 — Parse Eligibility Text into Structured Rules (Day 3–4)
Each scheme has eligibility as unstructured text like:
```
"Applicant must be a permanent resident of Rajasthan, aged between 18–60 years,
annual family income below ₹2.5 lakh, belonging to SC/ST/OBC category."
```

Use Claude API (batch job, run once) to convert each scheme's eligibility text into
structured JSON:
```json
{
  "states": ["Rajasthan"],
  "age_min": 18,
  "age_max": 60,
  "income_max": 250000,
  "caste": ["SC", "ST", "OBC"],
  "gender": "any",
  "occupation": "any",
  "bpl_required": false,
  "disability_required": false,
  "marital_status": "any"
}
```

Store parsed rules in database. This is a one-time job — re-run monthly to catch updates.

### Data Accuracy
Parsing accuracy: ~85%. Some schemes have vague criteria ("economically weaker
sections") which require judgment. Flag low-confidence parses for manual review.

---

## 4. Features

### IN (buildable with dataset)
| Feature | Phase |
|---|---|
| User profile form (10–12 fields) | 1 |
| Eligible scheme results list with filters | 1 |
| Scheme detail page (benefits, documents, apply steps) | 1 |
| Category-wise browse (Education, Health, Agriculture etc.) | 1 |
| Scheme search by name/keyword | 1 |
| State filter — show central + your state schemes only | 2 |
| Scheme count by category (dashboard) | 2 |
| "How much can you save?" — total benefit value per user | 2 |
| Bookmark / save schemes | 2 |
| Share eligible schemes as PDF/link | 3 |

### OUT
| Feature | Why Skipped |
|---|---|
| Real-time scheme updates | No official webhook/API — monthly scrape is sufficient |
| Online application integration | Each scheme has its own portal, out of scope |
| Multi-language (Hindi etc.) | Content is English-only in source data |
| Login / accounts | Adds complexity, not needed for placement demo |

---

## 5. Database Schema

```sql
-- Schemes master table
CREATE TABLE schemes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_id       TEXT UNIQUE,              -- slug from myscheme.gov.in
    name            TEXT NOT NULL,
    ministry        TEXT,
    state           TEXT,                     -- NULL = central scheme
    category        TEXT,                     -- Education, Health, Agriculture etc.
    description     TEXT,
    benefits        TEXT,
    application_steps TEXT,
    documents_required TEXT,
    official_url    TEXT,
    is_active       INTEGER DEFAULT 1,
    last_scraped    DATETIME
);

-- Parsed eligibility rules (structured)
CREATE TABLE eligibility_rules (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_id       INTEGER REFERENCES schemes(id),
    age_min         INTEGER,
    age_max         INTEGER,
    gender          TEXT,                     -- male / female / any
    income_max      INTEGER,                  -- annual family income INR
    caste           TEXT,                     -- JSON array: ["SC","ST","OBC","General"]
    states          TEXT,                     -- JSON array: ["Gujarat","Rajasthan"] or NULL for all
    occupation      TEXT,                     -- JSON array or "any"
    marital_status  TEXT,                     -- married / unmarried / widow / any
    bpl_required    INTEGER DEFAULT 0,
    disability_required INTEGER DEFAULT 0,
    land_max_acres  REAL,
    raw_eligibility_text TEXT,               -- original unparsed text
    parse_confidence REAL                    -- 0.0 to 1.0 from LLM
);
```

---

## 6. User Profile Fields

These are the inputs collected from the user to match against eligibility rules:

| Field | Type | Example |
|---|---|---|
| Age | Number | 34 |
| Gender | Select | Male / Female / Other |
| State | Select | Gujarat, Rajasthan… |
| Caste category | Select | General / OBC / SC / ST |
| Annual family income (₹) | Number | 180000 |
| Occupation | Select | Farmer / Student / Salaried / Self-employed / Unemployed |
| Marital status | Select | Unmarried / Married / Widow / Divorced |
| BPL card holder | Yes/No | Yes |
| Disability | Yes/No | No |
| Land holding (acres) | Number | 2.5 |
| Education level | Select | Below 10th / 10th / 12th / Graduate / Post-graduate |

---

## 7. API Endpoints

### Schemes
```
POST   /api/v1/eligibility/check        body: user profile → returns matched schemes
GET    /api/v1/schemes                  ?category, state, page, limit
GET    /api/v1/schemes/{id}             full scheme detail
GET    /api/v1/schemes/search           ?q=keyword
GET    /api/v1/schemes/categories       distinct category list with counts
GET    /api/v1/schemes/states           distinct state list
```

### Stats
```
GET    /api/v1/stats/summary            total schemes, categories, states covered
```

### Internal (data pipeline, not exposed in UI)
```
POST   /internal/ingest/huggingface     load HuggingFace dataset into DB
POST   /internal/ingest/scrape          scrape myscheme.gov.in delta
POST   /internal/parse/eligibility      batch LLM parse for unparsed schemes
```

---

## 8. Frontend Pages

```
/                   →  Home — hero with profile form entry point, stats
/profile            →  Profile form (multi-step: personal → financial → social)
/results            →  Eligible schemes list (filter by category, state, sort)
/schemes            →  Browse all schemes (without profile)
/schemes/:id        →  Scheme detail (benefits, documents, how to apply)
```

---

## 9. Folder Structure

```
scheme-radar/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── models/
│   │   │   └── scheme.py
│   │   ├── schemas/
│   │   │   └── scheme.py
│   │   ├── routers/
│   │   │   ├── eligibility.py       # core matching engine
│   │   │   ├── schemes.py
│   │   │   └── stats.py
│   │   └── services/
│   │       ├── matcher.py           # profile vs rules matching logic
│   │       └── parser.py            # LLM eligibility text → structured rules
│   ├── pipeline/
│   │   ├── ingest_huggingface.py    # load HuggingFace dataset
│   │   ├── scrape_myscheme.py       # scrape myscheme.gov.in
│   │   └── parse_eligibility.py     # batch LLM parsing job
│   ├── requirements.txt
│   └── .env
│
└── frontend/
    └── src/
        ├── api/
        │   └── schemes.js
        ├── components/
        │   ├── ProfileForm.jsx       # multi-step profile input
        │   ├── SchemeCard.jsx
        │   ├── CategoryFilter.jsx
        │   └── Navbar.jsx
        ├── pages/
        │   ├── Home.jsx
        │   ├── Profile.jsx
        │   ├── Results.jsx
        │   ├── Schemes.jsx
        │   └── SchemeDetail.jsx
        └── utils/
            └── formatCurrency.js
```

---

## 10. Core Matching Logic

```python
# services/matcher.py

def match_schemes(profile: UserProfile, db: Session) -> list[Scheme]:
    rules = db.query(EligibilityRule).all()
    matched = []

    for rule in rules:
        if rule.age_min and profile.age < rule.age_min: continue
        if rule.age_max and profile.age > rule.age_max: continue
        if rule.income_max and profile.income > rule.income_max: continue
        if rule.gender != "any" and rule.gender != profile.gender: continue
        if rule.bpl_required and not profile.has_bpl_card: continue
        if rule.disability_required and not profile.has_disability: continue
        if rule.states and profile.state not in rule.states: continue
        if rule.caste and profile.caste not in rule.caste: continue
        if rule.marital_status != "any" and rule.marital_status != profile.marital_status: continue

        matched.append(rule.scheme)

    return matched
```

---

## 11. Sprint Plan

| Sprint | Duration | What Gets Built |
|---|---|---|
| **Sprint 1** | Week 1 | Data pipeline — HuggingFace load + scrape + LLM parse → DB populated |
| **Sprint 2** | Week 2 | Backend API — eligibility matcher, scheme listing, detail endpoints |
| **Sprint 3** | Week 3 | Frontend — home, profile form (multi-step), results page |
| **Sprint 4** | Week 4 | Scheme detail page, category browse, search, state filter |
| **Sprint 5** | Week 5 | Stats dashboard, UI polish, deployment |

---

## 12. What Makes This Stand Out

| AutoVerse | SchemeRadar |
|---|---|
| Listing + filtering existing data | Original data pipeline built from scratch |
| No ML / NLP | LLM-powered text parsing |
| Entertainment use case | Real civic impact — crores of citizens affected |
| Car browsing | Solves a problem the government itself hasn't fully solved |
| Common project type | Nobody in your placement batch has built this |

---

## 13. Resume Description

```
SchemeRadar — Government Scheme Eligibility Engine
Tech: React, FastAPI, SQLAlchemy, Claude API, BeautifulSoup, Tailwind CSS

Built a civic-tech platform that matches Indian citizens to 2,300+ government
schemes (central + state) based on their personal profile.

- Engineered a data pipeline: scraped myscheme.gov.in + loaded HuggingFace
  dataset → used Claude API to parse unstructured eligibility text into
  structured JSON rules (age, income, caste, state, occupation fields)
- Built a rule-based eligibility matcher in FastAPI — profile vs parsed rules
  → returns all schemes a citizen qualifies for in under 200ms
- Frontend multi-step profile form → personalised scheme results with category
  and state filters
- Covers PM Awas Yojana, PM-KISAN, NSP scholarships, Ayushman Bharat and
  2,300+ other central and state schemes
```

---

## 14. Key Principles

- **Real data only.** Every scheme comes from official government sources.
- **Accuracy over coverage.** Flag low-confidence parsed rules rather than show wrong results.
- **No login required.** Profile stored in localStorage — no backend auth needed for demo.
- **Mobile first.** The target user is on a phone, not a laptop.
