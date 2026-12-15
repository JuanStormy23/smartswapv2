#!/usr/bin/env python3
"""SmartSwap v2 - Python backend entry point for serverless deployment.

Este archivo sirve como entry point para despliegue en:
- Cloudflare Workers (via wrangler)
- Vercel (serverless Python)
- Render (servicio web tradicional)
"""

import sys
import os

# Asegurar que el path correcto sea usado
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Set environment defaults if not already set
os.environ.setdefault("RATE_LIMIT_PER_MIN", "20")
os.environ.setdefault("OFF_USER_AGENT", "SmartSwap/0.2 (contact@example.com)")
os.environ.setdefault("OFF_LANG", "es")
os.environ.setdefault("OFF_COUNTRY", "colombia")
os.environ.setdefault("SMARTSWAP_DB", "smartswap.db")

if __name__ == "__main__":
    # Development entry point
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=os.environ.get("RELOAD", "").lower() in ("1", "true", "yes")
    )