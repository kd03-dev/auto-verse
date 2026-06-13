# SmartCar Database — Data Sources & Resources

Here are the best free resources, datasets, and API endpoints you can use to populate the SmartCar database. I have categorized them into static datasets (great for the data cleaning/CSV pipeline) and live APIs (if you want to fetch data dynamically).

---

## 📁 Free Static Datasets (Kaggle)

For a placement project, downloading a raw CSV file and writing a Python script to clean and insert it into SQLite is the most standard approach.

### 1. INDIAN CAR DATASET (by Shrey R Mishra)

- **What it is:** A comprehensive dataset scraped from CarWale containing technical specifications, variants, and ex-showroom pricing for the Indian market.
- **Key Columns:** Make, Model, Variant, Ex-Showroom_Price (requires string cleaning), Displacement, Fuel_Type, Mileage/Efficiency, and Body_Type.
- **Where to find it:** Search Kaggle for `"INDIAN CAR DATASET Shrey Mishra"`.

### 2. Indian Car Sell Dataset (by Milap Gohil)

- **What it is:** A dataset of over 140,000 used car listings in India, perfect if you want to calculate real-world depreciation based on actual resale values.
- **Key Columns:** Brand, Model, Year, Kilometers Driven, Fuel Type, and Selling Price.
- **Where to find it:** Search Kaggle for `"Indian Car Sell Dataset - Brand, Model & Price"`.

### 3. Comprehensive Vehicle Specifications Dataset (by Adarsh)

- **What it is:** Detailed technical specifications for cars (and motorcycles) drawn from leading Indian automotive portals.
- **Where to find it:** Search Kaggle for `"Comprehensive Vehicle Specifications Dataset"`.

---

## 🌐 Free REST API Endpoints (Live Data)

If you want to build an `ingestion.py` script that fetches data over the internet using `requests`, these are the best free tiers available.

### 1. API Ninjas: Cars API

This is the most reliable free API for vehicle specifications. It provides a massive database of global car models, engines, and fuel economy.

| Property | Detail |
|---|---|
| **Free Tier Limit** | 50,000 API calls per month |
| **Base URL** | `https://api.api-ninjas.com/v1/` |

**Useful Endpoints:**

| Endpoint | Description |
|---|---|
| `/carmodels?make={brand_name}` | Returns all models for a specific manufacturer (e.g., `make=audi`) |
| `/cars?make={brand}&model={model}` | Returns detailed specifications including `city_mpg`, `highway_mpg`, `fuel_type`, `cylinders`, and `year` |

### 2. API Ninjas: Electric Vehicle API

If you want to add a specific section to your dashboard comparing internal combustion engines (ICE) to EVs, this separate endpoint provides battery data.

| Property | Detail |
|---|---|
| **Endpoint** | `https://api.api-ninjas.com/v1/electricvehicle?model={model}` |
| **Returns** | Range, battery capacity, and charging times |

---

## 💡 Recommendation for Your Project

To make the project look as realistic as possible for a placement drive, download the **INDIAN CAR DATASET** from Kaggle. It already contains the prices in Rupees and mileage in kmpl, which fits perfectly with the Total Cost of Ownership (TCO) calculator logic. You can use Python's `pandas` to clean the currency symbols and text out of the CSV before loading it into your local SQLite database.
