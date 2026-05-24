# Product Intelligence Dashboard

An end-to-end web application for Flipkart sellers to monitor listing quality, compare competitor pricing, and receive actionable alerts.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18 (CDN), Chart.js, Vanilla CSS |
| Backend | Python 3.10+, FastAPI, Uvicorn |
| Storage | In-memory dict + JSON file persistence (`data_store.json`) |
| Video Extraction | Simulated/mocked (rule-based) |
| Competitor Data | Mock data + CSV upload + manual entry |

---

## How to Run Locally

### Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

API will be live at: `http://localhost:8000`  
Swagger docs at: `http://localhost:8000/docs`

### Frontend

Open `frontend/index.html` directly in your browser.

> The frontend points to `http://localhost:8000` by default.  
> To use a different backend URL, set `window.API_BASE` before the scripts load, or find-and-replace `http://localhost:8000` in `index.html`.

### Quick Demo

1. Start the backend
2. Open `frontend/index.html`
3. Click **"Load Demo Data"** on the Upload screen — this seeds 5 products + competitor prices instantly
4. Navigate to Dashboard, Products, Competitor Prices, and Alerts to explore

---

## How to Use the Deployed App

1. **Upload Screen** — Upload a product video (simulated extraction), a product CSV, or a competitor prices CSV. Toggle "Enhance Product Title" before uploading a video.
2. **Jobs Screen** — Auto-refreshing list of all processing jobs with status (PENDING → RUNNING → COMPLETED/FAILED/PARTIALLY_COMPLETED) and progress bar.
3. **Dashboard** — Summary metrics: total products, average quality score, issue counts by severity, missing images, invalid prices, out-of-stock count, weak listings.
4. **Products** — Filterable/searchable table. Click **View** to open a product detail page.
5. **Product Detail** — Shows all extracted attributes, listing issues with severity + suggested fix, enhanced title panel, and competitor price comparison. Inline edit enabled.
6. **Competitor Prices** — Per-product price comparison panel (our price vs. lowest/highest/average competitor). Includes recommended action and price gap %. Click **Refresh Prices** to simulate a re-fetch.
7. **Alerts** — In-app notification log. Filter by severity. Click to mark individual alerts read, or use **Mark All Read**.

---

## API Documentation

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check |
| GET | `/health` | System stats |
| POST | `/upload-video` | Upload product video, start extraction job |
| POST | `/upload-products-csv` | Upload product feed CSV |
| GET | `/jobs` | List all jobs |
| GET | `/jobs/{job_id}` | Get job status + progress |
| GET | `/products` | List products (filters: severity, category, has_alerts) |
| GET | `/products/{sku_id}` | Get full product details |
| PUT | `/products/{sku_id}` | Update product fields |
| GET | `/dashboard/quality-summary` | Dashboard summary metrics |
| GET | `/products/{sku_id}/issues` | Get product listing issues |
| POST | `/products/{sku_id}/enhance-title` | Generate enhanced title |
| POST | `/competitor-prices/upload` | Upload competitor price CSV |
| POST | `/competitor-prices/manual` | Add a single competitor price manually |
| POST | `/competitor-prices/refresh` | Simulate price refresh (background job) |
| GET | `/products/{sku_id}/competitor-prices` | Get competitor prices + analysis |
| GET | `/alerts` | List alerts (filter: severity, sku_id) |
| POST | `/alerts/{alert_id}/read` | Mark alert as read |
| POST | `/alerts/mark-all-read` | Mark all alerts read |
| POST | `/alerts/rules` | Create/update alert rules (stub) |
| POST | `/seed-demo-data` | Load sample data for demo |

Full interactive docs available at `/docs` (Swagger UI).

---

## Data Model

### Product
```json
{
  "sku_id": "SHOE001",
  "product_title": "Nike Blue Running Shoes",
  "brand": "Nike",
  "category": "Shoes",
  "price": "3999",
  "mrp": "4999",
  "availability": "in_stock",
  "color": "Blue",
  "size": "UK 9",
  "material": "Mesh",
  "description": "...",
  "image_url": "https://...",
  "source": "csv|video|demo",
  "issues": [...],
  "quality_score": 85,
  "title_enhancement": {...}
}
```

### Job
```json
{
  "job_id": "uuid",
  "type": "VIDEO_EXTRACTION|CSV_INGESTION|COMPETITOR_CSV|COMPETITOR_REFRESH",
  "status": "PENDING|RUNNING|COMPLETED|FAILED|PARTIALLY_COMPLETED",
  "progress": 0-100,
  "started_at": "ISO timestamp",
  "completed_at": "ISO timestamp",
  "error": null,
  "metadata": {},
  "failed_rows": []
}
```

### Alert
```json
{
  "alert_id": "uuid",
  "sku_id": "SHOE001",
  "severity": "HIGH|MEDIUM|LOW",
  "type": "LISTING_ISSUE|PRICE_UNCOMPETITIVE|PRICE_DROP",
  "message": "...",
  "created_at": "ISO timestamp",
  "is_read": false
}
```

### Competitor Price Record
```json
{
  "sku_id": "SHOE001",
  "platform": "Amazon",
  "competitor_price": 3499,
  "currency": "INR",
  "competitor_url": "https://...",
  "last_checked_at": "ISO timestamp"
}
```

---

## Deployment Links

> Replace with actual deployed URLs after deploying.

| Service | URL |
|---------|-----|
| Frontend | Deploy `frontend/index.html` on **Netlify** (drag-drop the file) or **Vercel** |
| Backend | Deploy `backend/` on **Railway**, **Render**, or **Fly.io** using `uvicorn main:app --host 0.0.0.0 --port $PORT` |

### Deploying to Render (Backend)
1. Push `backend/` to a GitHub repo
2. Create a new **Web Service** on Render
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`

### Deploying Frontend to Netlify
1. Open [netlify.com](https://netlify.com) → "Add new site" → "Deploy manually"
2. Drag and drop the `frontend/` folder
3. Done — you'll get a public URL

---

## Assumptions Made

1. **Video extraction is simulated**: Real OCR/AI frame analysis is mocked with a randomised product template. The architecture (background job, status tracking, fallback to CSV) is fully wired.
2. **Competitor prices use mock data**: No live web scraping. Prices come from seeded mock data, CSV upload, or manual entry — as per assignment guidance.
3. **Storage is in-memory + JSON**: `data_store.json` persists across restarts. A SQL/NoSQL database would be used in production.
4. **No authentication**: Auth was listed as a bonus feature and is not implemented.
5. **Title enhancement is rule-based**: Uses attribute injection and a keyword map rather than an LLM call (API keys not assumed).
6. **Price refresh simulates variance**: Applying a ±5% random variation to existing prices to simulate re-fetching.

---

## What is Real vs Mocked

| Feature | Status |
|---------|--------|
| REST API endpoints | ✅ Real — fully functional FastAPI |
| Product validation rules | ✅ Real — 11 rule checks with severity |
| Job status tracking | ✅ Real — background tasks with progress |
| CSV ingestion & parsing | ✅ Real — using Python `csv` module |
| Title enhancement logic | ✅ Real — attribute + keyword injection |
| Competitor price analysis | ✅ Real — lowest/highest/average/gap/% diff |
| Alerts engine | ✅ Real — generated from rule checks |
| Price refresh job | ✅ Real — background job with ±5% variation |
| Video frame extraction | ⚙️ Mocked — returns a randomised product template |
| OCR / AI vision | ⚙️ Mocked — clearly stated in UI |
| External notifications | ⚙️ Not implemented (bonus feature) |
| Scheduled background refresh | ⚙️ Manual trigger (bonus for auto-schedule) |
| Live competitor scraping | ❌ Not implemented (per assignment: not required) |

---

## Trade-offs and Known Limitations

- **Concurrency**: `jobs` dict is shared in-process. Under real load, use Redis/Celery for job queuing.
- **Persistence**: JSON file is fine for a demo; a real app would use PostgreSQL or MongoDB.
- **Video extraction**: Without an actual AI vision API (e.g. Gemini, GPT-4o), we cannot extract real product attributes from frames. The architecture supports plugging one in.
- **Single-file frontend**: Using CDN React keeps setup zero-dependency, but a proper Vite/Next.js build would be better for scale.
- **No auth**: Adding JWT auth would require an additional library and login flow.

---

## What I Would Improve With More Time

1. Integrate Google Gemini or GPT-4o Vision for real video frame extraction and OCR
2. Add PostgreSQL for persistent relational storage with proper indexes
3. Implement Celery + Redis for production-grade background job processing
4. Add scheduled price refresh using APScheduler or Celery beat
5. Send real email/Slack alerts via SendGrid / Slack Webhooks
6. Build a price history chart using Chart.js in the competitor panel
7. Add JWT authentication and multi-seller support
8. Generate downloadable PDF quality reports
9. Implement a product-level recommendation engine (suggested actions beyond just alerts)
10. Deploy with Docker Compose for one-command local setup

---

## Sample Files

| File | Description |
|------|-------------|
| `sample_data/products.csv` | 7 sample products with various quality issues |
| `sample_data/competitor_prices.csv` | 12 competitor price records across 5 SKUs |

---

*Built for Quantacus Intern Assignment 2026 — Product Intelligence Dashboard*
