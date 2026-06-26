"""
Exports the current SQLite database to a MSSQL-compatible SQL script.

Generates:
  - DROP + CREATE TABLE statements with correct MSSQL types
  - SET IDENTITY_INSERT ON/OFF for ID columns
  - Batched INSERT statements (500 rows per batch to avoid MSSQL limits)
  - Foreign key constraint

Output: export/autoverse_mssql.sql
Run from the backend/ directory:
    python pipeline/export_to_mssql.py
"""

from __future__ import annotations

import os
import sys
import json
from datetime import datetime

sys.path.insert(0, ".")
from app.database import engine
from sqlalchemy import text

OUTPUT_DIR = "export"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "autoverse_mssql.sql")
BATCH_SIZE = 500


def esc(val) -> str:
    """Escape a value for MSSQL SQL string literal."""
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float)):
        return str(val)
    # string — escape single quotes by doubling them
    return "N'" + str(val).replace("'", "''") + "'"


def write_header(f):
    f.write(f"-- AutoVerse MSSQL Export\n")
    f.write(f"-- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    f.write(f"-- Source: SQLite (autoverse.db)\n")
    f.write(f"-- Target: Microsoft SQL Server\n")
    f.write(f"--\n")
    f.write(f"-- Instructions:\n")
    f.write(f"--   1. Open SSMS and connect to your SQL Server instance\n")
    f.write(f"--   2. Create a new database named 'AutoVerse' (or use existing)\n")
    f.write(f"--   3. Open this file and execute (F5)\n")
    f.write(f"--\n\n")
    f.write("USE AutoVerse;\nGO\n\n")


def write_brands_table(f, rows):
    f.write("-- ============================================================\n")
    f.write("-- TABLE: brands\n")
    f.write("-- ============================================================\n\n")

    f.write("IF OBJECT_ID('dbo.cars', 'U') IS NOT NULL DROP TABLE dbo.cars;\n")
    f.write("IF OBJECT_ID('dbo.brands', 'U') IS NOT NULL DROP TABLE dbo.brands;\n")
    f.write("GO\n\n")

    f.write("""\
CREATE TABLE dbo.brands (
    id   INT           NOT NULL,
    name NVARCHAR(100) NOT NULL,
    CONSTRAINT PK_brands PRIMARY KEY (id)
);
GO

""")

    f.write("SET IDENTITY_INSERT dbo.brands OFF;\n")
    f.write("GO\n\n")

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i:i + BATCH_SIZE]
        f.write("INSERT INTO dbo.brands (id, name) VALUES\n")
        lines = []
        for row in batch:
            lines.append(f"    ({esc(row['id'])}, {esc(row['name'])})")
        f.write(",\n".join(lines) + ";\n")
        f.write("GO\n\n")


def write_cars_table(f, rows):
    f.write("-- ============================================================\n")
    f.write("-- TABLE: cars\n")
    f.write("-- ============================================================\n\n")

    f.write("""\
CREATE TABLE dbo.cars (
    id             INT              NOT NULL,
    brand_id       INT              NOT NULL,
    model          NVARCHAR(100)    NOT NULL,
    year           INT              NULL,
    fuel_type      NVARCHAR(50)     NULL,
    transmission   NVARCHAR(50)     NULL,
    price          DECIMAL(15, 2)   NULL,
    mileage        DECIMAL(8, 2)    NULL,
    engine_cc      INT              NULL,
    seats          INT              NULL,
    service_cost   DECIMAL(15, 2)   NULL,
    view_count     INT              NOT NULL DEFAULT 0,
    compare_count  INT              NOT NULL DEFAULT 0,
    is_active      INT              NOT NULL DEFAULT 1,
    created_at     DATETIME         NULL,
    image_url      NVARCHAR(500)    NULL,
    gallery_images NVARCHAR(MAX)    NULL,
    CONSTRAINT PK_cars PRIMARY KEY (id),
    CONSTRAINT FK_cars_brands FOREIGN KEY (brand_id) REFERENCES dbo.brands(id)
);
GO

""")

    cols = (
        "id, brand_id, model, year, fuel_type, transmission, "
        "price, mileage, engine_cc, seats, service_cost, "
        "view_count, compare_count, is_active, created_at, "
        "image_url, gallery_images"
    )

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i:i + BATCH_SIZE]
        f.write(f"INSERT INTO dbo.cars ({cols}) VALUES\n")
        lines = []
        for row in batch:
            vals = ", ".join([
                esc(row["id"]),
                esc(row["brand_id"]),
                esc(row["model"]),
                esc(row["year"]),
                esc(row["fuel_type"]),
                esc(row["transmission"]),
                esc(row["price"]),
                esc(row["mileage"]),
                esc(row["engine_cc"]),
                esc(row["seats"]),
                esc(row["service_cost"]),
                esc(row["view_count"]),
                esc(row["compare_count"]),
                esc(row["is_active"]),
                esc(row["created_at"]),
                esc(row["image_url"]),
                esc(row["gallery_images"]),
            ])
            lines.append(f"    ({vals})")
        f.write(",\n".join(lines) + ";\n")
        f.write("GO\n\n")
        print(f"  cars: wrote rows {i+1}–{min(i+BATCH_SIZE, len(rows))}")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with engine.connect() as conn:
        brands = [dict(r._mapping) for r in conn.execute(text("SELECT * FROM brands ORDER BY id"))]
        cars   = [dict(r._mapping) for r in conn.execute(text("SELECT * FROM cars   ORDER BY id"))]

    print(f"Exporting {len(brands)} brands and {len(cars)} cars...")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        write_header(f)
        write_brands_table(f, brands)
        write_cars_table(f, cars)

        # summary footer
        f.write("-- ============================================================\n")
        f.write(f"-- Export complete: {len(brands)} brands, {len(cars)} cars\n")
        f.write("-- ============================================================\n")

    size_kb = os.path.getsize(OUTPUT_FILE) / 1024
    print(f"\nDone → {OUTPUT_FILE}  ({size_kb:.0f} KB)")
    print(f"Share this file with your colleague — run it in SSMS on their AutoVerse database.")


if __name__ == "__main__":
    main()
