# SmartSwap v2 — Multi-Device Web Deployment Guide

SmartSwap runs a **Python FastAPI** backend (`app/main.py`) that handles all Open Food Facts lookups, nutritional scoring, allergen/diet safety checks, plausibility validation, SQLite caching, and optional AI tie-breaking (`app/service.py`).

To publish this as a public website everyone can search and use on **phones, tablets, and desktops** without touching the Python logic or Open Food Facts integration, deploy to a platform that supports Python natively:

---

## 1. Vercel (Recommended — Netlify-style workflow with native Python/FastAPI)

Vercel works just like Netlify (connect GitHub → instant public `https://*.vercel.app` HTTPS URL, global CDN, free Hobby tier, zero sleeping), **and** natively runs FastAPI (`app/main.py`) with Fluid Compute.

### Deploy via GitHub (easiest)
1. Push this repository to GitHub.
2. Go to [vercel.com](https://vercel.com) → **Add New… → Project** and import your repository.
3. Keep the default settings (`vercel.json` and `.python-version` are already configured).
4. Optional environment variables in **Settings → Environment Variables**:
   - `OFF_USER_AGENT`: `SmartSwap/0.2 (your-email@example.com)`
   - `OFF_LANG`: `es`
   - `OFF_COUNTRY`: leave empty or set e.g. `spain`, `mexico`, `colombia`
   - `RATE_LIMIT_PER_MIN`: `60`
   - `ANTHROPIC_API_KEY`: optional, only if you want AI tie-breaking
5. Click **Deploy**. Your public URL works immediately on any device.

### Deploy via CLI
```bash
npx vercel --prod
```

> **Note on SQLite in serverless:** `app/store.py` automatically copies the bundled `smartswap.db` seed cache to `/tmp/smartswap.db` when running on a read-only serverless filesystem so caching and queries work without errors.

---

## 2. Render (Persistent Python Web Service)

`render.yaml` is configured for Render Blueprints and one-click web services:
1. Push this repo to GitHub.
2. In [render.com](https://render.com), choose **New → Blueprint** (or **Web Service**).
3. Render reads `render.yaml`:
   - Build: `pip install -r requirements.txt`
   - Start: `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health check: `/health`

---

## 3. Railway / Fly.io / Cloud Run (Docker or Procfile)

`Dockerfile` and `Procfile` are included at the repo root:
```bash
docker build -t smartswap .
docker run -p 8000:8000 smartswap
```

---

## 4. Want a `*.netlify.app` URL specifically? (Reverse Proxy)

Netlify Functions natively run **JavaScript, TypeScript, and Go** (not Python/FastAPI).  
If you want a Netlify domain **without** rewriting or breaking the Python logic:
1. Deploy the Python backend first on **Render** or **Vercel** (steps 1 or 2 above).
2. Point a Netlify site to that backend using a `netlify.toml` reverse proxy:
   ```toml
   [[redirects]]
     from = "/*"
     to = "https://YOUR-BACKEND-URL.onrender.com/:splat"
     status = 200
     force = true
   ```
This preserves 100% of the Python FastAPI logic, SSR pages, `/api/swap`, and Open Food Facts calls.

---

## Mobile & Multi-Device Features

- **Responsive layout (320px → desktop):** Adapts automatically to phones, tablets, and wide monitors with light/dark theme support.
- **PWA ("Add to Home Screen"):** Served with `/manifest.json`, `/sw.js`, and app icons so users on Android/iOS/Desktop can install it like an app.
- **Camera Barcode Scanner:** Supported mobile browsers automatically show an **Escanear** button using native `BarcodeDetector`.
- **URL-based Sharing:** Every search is shareable via URL (`/?q=Pepsi`), with a one-tap **Compartir resultado** button.
