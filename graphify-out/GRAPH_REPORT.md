# Graph Report - smartswapv2  (2026-12-14)

## Corpus Check
- Corpus is ~15,789 words - fits in a single context window. You may not need a graph.

## Summary
- 248 nodes · 463 edges · 16 communities (10 shown, 6 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 26 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Home UI & Product Cards
- Country Catalog & Matching
- AI Swap & Entry Point
- HTTP API & Routing
- Product Model & OFF Parsing
- Preferences & Swap Flow
- Open Food Facts Client
- SQLite Cache Store
- PWA Manifest
- Render Deployment Config
- Vercel Deployment Config
- Service Worker Assets
- Test Suite Overview

## God Nodes (most connected - your core abstractions)
1. `run_swap()` - 24 edges
2. `Store` - 18 edges
3. `Product` - 17 edges
4. `OFFClient` - 17 edges
5. `normalize_country()` - 15 edges
6. `matches_country()` - 12 edges
7. `make()` - 12 edges
8. `test_web_assets_pwa_health_and_edge_cases()` - 11 edges
9. `OFFError` - 10 edges
10. `validate()` - 10 edges

## Surprising Connections (you probably didn't know these)
- `Barcode Scanner Modal` --semantically_similar_to--> `Camera Barcode Scanner (BarcodeDetector)`  [INFERRED] [semantically similar]
  app/templates/home.html → DEPLOYMENT_GUIDE.md
- `test_http_cache_retry_stale_and_throttle()` --uses--> `OFFError`  [INFERRED]
  tests/test_flow.py → app/off_client.py
- `Jinja2 Dependency` --references--> `SmartSwap Home Page Template`  [INFERRED]
  requirements.txt → app/templates/home.html
- `test_ai_is_constrained()` --calls--> `_clean()`  [EXTRACTED]
  tests/test_flow.py → app/ai.py
- `test_http_layer_html_and_rate_limit()` --calls--> `render_page()`  [EXTRACTED]
  tests/test_flow.py → app/main.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Multi-Device Deployment Options** — deployment_guide_vercel_deployment, deployment_guide_render_deployment, deployment_guide_docker_deployment, deployment_guide_netlify_reverse_proxy [EXTRACTED 1.00]
- **Home Search to Alternative Flow** — app_templates_home_search_form, app_templates_home_original_product_card, app_templates_home_best_alternative_card, app_templates_home_monthly_impact_display [EXTRACTED 1.00]

## Communities (16 total, 6 thin omitted)

### Community 0 - "Home UI & Product Cards"
Cohesion: 0.05
Nodes (44): Allergen, Diet and Serving Filters, Barcode Scanner Modal, Best Alternative Card, Country Selector Dialog, SmartSwap Home Page Template, Monthly Impact Display, Nutri-Score and NOVA Badges, Original Product Card (+36 more)

### Community 1 - "Country Catalog & Matching"
Cohesion: 0.08
Nodes (18): country_info(), matches_country(), normalize_country(), _plain(), allowed(), assess(), confidence(), deltas() (+10 more)

### Community 2 - "AI Swap & Entry Point"
Cohesion: 0.09
Nodes (4): choose_with_ai(), _clean(), _slim(), _open_rw()

### Community 3 - "HTTP API & Routing"
Cohesion: 0.14
Nodes (13): api_swap(), _check_rate(), _client_ip(), favicon(), health(), home(), manifest(), _num() (+5 more)

### Community 4 - "Product Model & OFF Parsing"
Cohesion: 0.15
Nodes (8): Per100, Product, _num(), parse_product(), _retry_after(), validate(), test_http_layer_html_and_rate_limit(), test_validation_and_derivations()

### Community 5 - "Preferences & Swap Flow"
Cohesion: 0.18
Nodes (11): Prefs, _explain(), run_swap(), make(), Net, test_ai_is_constrained(), test_allergen_filter_is_safe_by_default(), test_http_cache_retry_stale_and_throttle() (+3 more)

### Community 6 - "Open Food Facts Client"
Cohesion: 0.16
Nodes (3): OFFClient, OFFError, main()

### Community 8 - "PWA Manifest"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, lang, name, scope, short_name (+2 more)

### Community 9 - "Render Deployment Config"
Cohesion: 0.18
Nodes (10): key, value, services, buildCommand, envVars, healthCheckPath, name, runtime (+2 more)

### Community 10 - "Vercel Deployment Config"
Cohesion: 0.33
Nodes (5): includeFiles, maxDuration, functions, app/main.py, $schema

## Knowledge Gaps
- **18 isolated node(s):** `Nutritional Scoring`, `Plausibility Validation`, `Serverless SQLite Seed Cache (app/store.py to /tmp)`, `Craving Similarity by Subcategory`, `Responsive Multi-Device PWA Design` (+13 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 107 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Store` connect `SQLite Cache Store` to `Country Catalog & Matching`, `AI Swap & Entry Point`, `HTTP API & Routing`, `Product Model & OFF Parsing`, `Preferences & Swap Flow`, `Open Food Facts Client`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `Product` (e.g. with `OFFClient` and `validate()`) actually correct?**
  _`Product` has 3 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Nutritional Scoring`, `Plausibility Validation`, `Serverless SQLite Seed Cache (app/store.py to /tmp)` to the rest of the system?**
  _18 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Home UI & Product Cards` be split into smaller, more focused modules?**
  _Cohesion score 0.05496828752642706 - nodes in this community are weakly interconnected._
- **Why does `run_swap()` connect `Preferences & Swap Flow` to `Country Catalog & Matching`, `AI Swap & Entry Point`, `HTTP API & Routing`, `Product Model & OFF Parsing`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._
- **Should `Country Catalog & Matching` be split into smaller, more focused modules?**
  _Cohesion score 0.08194905869324474 - nodes in this community are weakly interconnected._
- **Why does `OFFClient` connect `Open Food Facts Client` to `Country Catalog & Matching`, `HTTP API & Routing`, `Product Model & OFF Parsing`, `Preferences & Swap Flow`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._