# SmartSwap v2

Aplicación web multi-dispositivo para encontrar alternativas más saludables usando **Open Food Facts** y scoring nutricional en Python.

## Características

- **Motor Python completo (`app/`):** validación de plausibilidad, filtrado seguro de alérgenos y dieta (`vegan` / `vegetarian`), similitud de antojo por subcategoría, scoring nutricional, cálculo de impacto mensual y desempate opcional con IA.
- **Cliente Open Food Facts resiliente (`app/off_client.py`):** caché SQLite persistente, control de tasa, reintentos y respaldo local si falla la red.
- **Funciona en cualquier dispositivo:** diseño responsive (móvil, tablet y escritorio), tema claro/oscuro, escáner de código de barras en navegadores compatibles e instalable como PWA (`manifest.json` + `/sw.js`).

## Ejecutar localmente

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Abre `http://127.0.0.1:8000` (o desde tu celular en la misma red Wi-Fi usando la IP local de tu PC).

## Publicar en Internet (para cualquier usuario y dispositivo)

Consulta [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) para desplegar sin modificar la lógica Python ni la API de Open Food Facts:
- **Vercel** (`vercel.json` — experiencia tipo Netlify con soporte nativo para Python + FastAPI).
- **Render** (`render.yaml` — servicio Python tradicional con `/health`).
- **Docker / Railway / Fly.io** (`Dockerfile`, `Procfile`).

## Pruebas

```powershell
python -m pytest tests/ -v
```
