# Dirección de Arte: Precision Nutrition / Editorial (Reemplazo de Material You)

## Reglas Técnicas Intocables
- NO modifiques `id`, `data-*`, nombres de clases usados como selectores en JS, ni la lógica de `BarcodeDetector`, `localStorage` o Service Worker.
- Mantén intacta la estructura de endpoints FastAPI y verifica que `pytest` (los 23 tests en `test_flow.py`) pase al 100%.

## Adiós Material You (Qué eliminar)
- Elimina el sistema de "tonal surfaces" y tarjetas redondeadas anidadas (`border-radius: 28px` / `9999px` en bloques grandes). Usa radios nítidos y contenidos (`6px` a `10px`).
- Elimina las 4 tarjetas de pasos con fondos de colores distintos (verde, azul, oliva).
- Elimina el selector de 4 paletas de colores del header. Deja solo el toggle de Modo Oscuro / Modo Claro.
- Elimina el relleno visual innecesario (badges redundantes como "Opcional" o textos explicativos repetidos).

## Estética Objetivo: "Instrumentación Nutricional" (Estilo Linear / Whoop / Yuka Pro)
1. **Tipografía de alto contraste:**
   - Títulos y marca: `Plus Jakarta Sans` (peso 700/800, `letter-spacing: -0.03em`).
   - Datos nutricionales, gramos, kcal, porcentajes, Nutri-Score y NOVA: `JetBrains Mono` con `font-variant-numeric: tabular-nums`.
   - Interfaz y cuerpo: `Inter` o `Geist`.
2. **Paleta Monocromática + 1 Acento Quirúrgico:**
   - **Dark Mode (Default):** Fondo `#090A0B`, Superficies `#111315`, Bordes `1px solid #22252A`, Texto `#F3F4F6`, Texto secundario `#9CA3AF`.
   - **Light Mode:** Fondo `#F9FAFB`, Superficies `#FFFFFF`, Bordes `1px solid #E5E7EB`, Texto `#111827`, Texto secundario `#4B5563`.
   - **Acento Único:** Verde Esmeralda vibrante (`#10B981` en dark / `#059669` en light). Úsalo SOLO para el botón principal "Buscar", indicadores de mejora nutricional (`-100% azúcar`) y estados activos.
   - **Etiquetas Nutri-Score / NOVA:** Estilo "pill técnico" con borde de `1px`, fondo al 12% de opacidad y texto monoespaciado (ej. `NUTRI-SCORE D` en ámbar/rojo sutil, `NUTRI-SCORE B` en esmeralda).
3. **Jerarquía de Pantalla (Home):**
   - **Header minimalista:** Logo a la izquierda, toggle de tema y selector de país (`CO Colombia`) integrados de forma limpia a la derecha sin cajas pesadas.
   - **Buscador tipo Command Bar (Spotlight):** Un único input protagonista, limpio, con el botón de escanear código de barras bien visible a la par del botón "Buscar", y las sugerencias (`Pepsi`, `Doritos`, `Nutella`, `Yogurt`) como enlaces de texto sutiles debajo.
   - **Hero Asimétrico:** Título y propuesta de valor directos sobre el fondo (sin tarjeta contenedora) a la izquierda; a la derecha, una ficha técnica comparativa (`Pepsi` → `Pepsi Zero`) con una barra o dato destacado del ahorro mensual real.
   - **Flujo de 4 pasos y métricas:** Una sola barra horizontal o grid dividido únicamente por líneas finas (`1px solid`), sin cajas flotantes separadas.