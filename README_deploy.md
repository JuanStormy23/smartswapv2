# SmartSwap v2 - Despliegue en Render.com (Alternative B)

## Resumen
Proyecto que sustituye alimentos por opciones más saludables usando Open Food Facts + algoritmo de scoring nutricial. Se despliega en Render.com manteniendo el backend Python con FastAPI.

## Cómo probar localmente (desarrollo)

```powershell
cd C:\Users\Usuario\Desktop\smartswap_v2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Luego abre: http://127.0.0.1:8000

## Despliegue en Render.com

### Paso 1: Subir a GitHub
1. Haz push de este repositorio a GitHub (puedes usar GitHub Desktop o `git push`).

### Paso 2: Crear Web Service en Render
1. Ve a [render.com](https://render.com) y crea una cuenta gratuita.
2. New > Web Service.
3. Conecta tu repositorio de GitHub.
4. Configura:
   - **Name:** smartswap (o el nombre que quieras)
   - **Environment:** Python
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Plan:** Free

### Paso 3: Variables de entorno en Render
En la sección "Environment" agrega:
- `ANTHROPIC_API_KEY=sk-ant-...` (opcional, solo si quieres desempate con IA)
- `OFF_USER_AGENT=SmartSwap/0.2 (tu-correo@ejemplo.com)`
- `OFF_LANG=es`
- `OFF_COUNTRY=` (dejar vacío o poner `spain`)
- `SMARTSWAP_DB=smartswap.db`
- `RATE_LIMIT_PER_MIN=20`

### Paso 4: Desplegar
D clic "Create Web Service". Render construirá e iniciará tu servicio.

### Paso 5: Usar la aplicación
Una vez desplegado, tu URL será algo como: `https://smartswap.onrender.com`

Abre esa URL en cualquier navegador y verás la interfaz completa. Puedes buscar productos (ej. "pepsi") y ver las alternativas sugeridas.

## Limitaciones de la cuenta Free
- El servidor "duerme" después de 15 min inactivo (primeros 70 min/día).
- Las primeras consultas pueden tardar 30-60 s al despertar.
- Máx. 300,000 horas de instancia/mes en plan Free.

## Alternativa más barata sin dormir: Railway o Fly.io
Si quieres que el servicio este siempre activo sin dormir, considera Railway o Fly.io (también tienen planes gratuitos con más horas).