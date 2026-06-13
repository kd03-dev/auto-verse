# How to Run This Project

---

## Before Running on Windows — Read This First

macOS made the following changes to the codebase. Before running on Windows, Claude
must handle each one:

| File | What macOS changed | Action needed on Windows |
|---|---|---|
| `backend/requirements.txt` | Versions changed, `pyodbc` removed | Do NOT use `pip install -r requirements.txt`. Use the pip command below instead — it has correct versions + pyodbc |
| `backend/.env` | Changed to `sqlite:///./autoverse.db` | Restore your original MSSQL connection string (see format below) |
| `backend/app/database.py` | Added `check_same_thread` connect arg for SQLite | No action — it is conditional, has no effect on MSSQL |
| `backend/ingest.py` | Added `from __future__ import annotations` | No action — harmless on all Python versions |
| `backend/app/routers/cars.py` | Added `from __future__ import annotations` | No action — harmless on all Python versions |
| `backend/app/routers/calculators.py` | Added `from __future__ import annotations` | No action — harmless on all Python versions |
| `backend/app/schemas/car.py` | Added `from __future__ import annotations` | No action — harmless on all Python versions |

---

## Windows (MSSQL)

The project is already set up with SQL Server on this machine. Just install dependencies and start the servers.

> **Note:** macOS changed the package versions in `requirements.txt` to get the project
> running. The original versions from Windows were:
> ```
> fastapi==0.136.3          → changed to 0.128.8
> sqlalchemy==2.0.50        → changed to 2.0.36
> pydantic==2.13.4          → changed to 2.10.6
> pydantic-settings==2.14.1 → changed to 2.7.1
> pyodbc==5.3.0             → removed entirely (macOS uses SQLite, not needed there)
> ```
> The current `requirements.txt` in the repo has the macOS versions. Use the command
> below which installs the correct versions for Windows including `pyodbc`.

```cmd
cd backend
python -m venv venv
venv\Scripts\activate
pip install fastapi==0.128.8 uvicorn[standard]==0.34.0 sqlalchemy==2.0.36 pydantic==2.10.6 pydantic-settings==2.7.1 python-dotenv==1.1.0 pyodbc==5.3.0
```

If your Python version is 3.9, also run:
```cmd
pip install eval_type_backport
```

Restore `backend\.env` to your original MSSQL connection string. The format is:
```
DATABASE_URL=mssql+pyodbc://<server>/<database>?driver=ODBC+Driver+17+for+SQL+Server&trusted_connection=yes
```
For example, if your server is `localhost` and database is `your_db_name`:
```
DATABASE_URL=mssql+pyodbc://localhost/your_db_name?driver=ODBC+Driver+17+for+SQL+Server&trusted_connection=yes
```
If using a named instance like `SQLEXPRESS`:
```
DATABASE_URL=mssql+pyodbc://localhost\SQLEXPRESS/your_db_name?driver=ODBC+Driver+17+for+SQL+Server&trusted_connection=yes
```

Start the backend:
```cmd
uvicorn app.main:app --reload --port 8000
```

Start the frontend:
```cmd
cd ..\frontend
npm install
npm run dev
```

---

## macOS (SQLite)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install fastapi==0.128.8 uvicorn[standard]==0.34.0 sqlalchemy==2.0.36 pydantic==2.10.6 pydantic-settings==2.7.1 python-dotenv==1.1.0
```

If your Python version is 3.9, also run:
```bash
pip install eval_type_backport
```

Create `backend/.env`:
```
DATABASE_URL=sqlite:///./autoverse.db
```

Load the data (run once):
```bash
python ingest.py
```

Start the backend:
```bash
venv/bin/uvicorn app.main:app --reload --port 8000
```

Start the frontend:
```bash
cd ../frontend
npm install
npm run dev
```

---

App runs at `http://localhost:5173` — API at `http://localhost:8000`
