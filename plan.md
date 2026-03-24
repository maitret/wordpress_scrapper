# Plan: WP_Scrapper — WordPress Static Site Generator

## TL;DR
Herramienta en Python que convierte sitios WordPress en HTML estático. Recibe URL + parámetros vía CLI, archivo de config, o API REST (FastAPI). Incluye GUI (Vue 3 SPA). Crawlea el sitio, descarga recursos locales (ignora CDN), reescribe URLs (cambio de dominio y/o rutas relativas), y guarda todo en `/webs/{dominio}/`. Soporta autenticación WP, rendering JS con Playwright, optimización de imágenes, y subida automática a Git/S3/GCS/Azure.

---

## Decisiones confirmadas
- **Lenguaje**: Python 3.10+
- **Interfaz**: CLI (argparse) + config JSON + API REST (FastAPI) + GUI (Vue 3 SPA)
- **URL rewriting**: Cambio de dominio + conversión a rutas relativas (ambos, configurable)
- **Concurrencia**: Configurable (secuencial con delay o concurrente con asyncio/aiohttp)
- **Autenticación WP**: Dos opciones — login form automático (user/password) o importar cookies del navegador — seleccionable por config
- **JS Rendering**: Playwright headless — opcional, se activa por flag
- **Profundidad**: Configurable (todo el sitio, solo URL dada, o profundidad máxima N)
- **Recursos**: Descargar solo locales (mismo dominio), mantener referencias CDN intactas
- **Optimización imágenes**: Compresión/conversión WebP con Pillow — opcional por config
- **Subida automática**: Git, AWS S3, GCS, Azure Blob — seleccionable al ejecutar
- **Persistencia API**: SQLite para historial de jobs entre reinicios
- **GUI**: Vue 3 + Vite como SPA separada consumiendo la API
- **Salida**: `/webs/{dominio}/` con estructura de carpetas preservada

---

## Arquitectura

```
wp_scrapper/
├── main.py                  # Entry point CLI
├── api.py                   # FastAPI server + CORS para SPA
├── config.py                # Modelo de configuración (Pydantic)
├── db.py                    # SQLite para persistencia de jobs
├── core/
│   ├── __init__.py
│   ├── crawler.py           # Motor de crawling (descubrimiento de URLs)
│   ├── downloader.py        # Descarga de páginas y recursos
│   ├── url_rewriter.py      # Reescritura de URLs en HTML/CSS
│   ├── resource_filter.py   # Filtro CDN vs local
│   ├── auth.py              # Autenticación WP: login automático o importar cookies
│   ├── renderer.py          # Rendering JS con Playwright
│   └── image_optimizer.py   # Compresión/conversión de imágenes
├── uploaders/
│   ├── __init__.py
│   ├── git_uploader.py      # Push a Git repo
│   ├── s3_uploader.py       # Upload a AWS S3
│   ├── gcs_uploader.py      # Upload a Google Cloud Storage
│   └── azure_uploader.py    # Upload a Azure Blob Storage
├── utils/
│   ├── __init__.py
│   ├── url_utils.py         # Helpers para parsing/normalización de URLs
│   └── file_utils.py        # Helpers para guardar archivos, crear directorios
├── frontend/                # Vue 3 + Vite SPA
│   ├── package.json
│   ├── vite.config.js
│   ├── index.html
│   └── src/
│       ├── App.vue
│       ├── main.js
│       ├── views/
│       │   ├── Dashboard.vue      # Lista de jobs + nuevo scrape
│       │   ├── NewScrape.vue      # Formulario para iniciar scraping
│       │   └── JobDetail.vue      # Detalle y progreso de un job
│       ├── components/
│       │   ├── JobCard.vue
│       │   ├── ProgressBar.vue
│       │   └── ConfigForm.vue
│       └── api/
│           └── client.js          # Axios client para la API
├── webs/                    # Output directory (gitignored)
├── requirements.txt
├── config.example.json      # Ejemplo de configuración
├── .gitignore
└── README.md
```

---

## Steps

### Fase 1: Fundación (config + estructura)

1. **Crear estructura del proyecto** — Inicializar carpetas y archivos base: `requirements.txt`, `.gitignore`, `README.md`, `config.example.json`
   - `requirements.txt`: requests, beautifulsoup4, lxml, fastapi, uvicorn, pydantic, aiohttp, playwright, Pillow, boto3, google-cloud-storage, azure-storage-blob, gitpython
   
2. **Implementar `config.py`** — Modelo Pydantic con todos los parámetros:
   - `url` (str, requerido): URL del sitio WordPress
   - `output_dir` (str, default: `./webs`): Directorio de salida
   - `new_domain` (str, opcional): Nuevo dominio para reescritura
   - `use_relative_paths` (bool, default: True): Convertir a rutas relativas
   - `max_depth` (int, default: 0 = infinito): Profundidad máxima de crawling
   - `concurrency` (int, default: 1): Número de descargas simultáneas
   - `delay` (float, default: 1.0): Segundos entre requests (modo secuencial)
   - `user_agent` (str): User-Agent personalizable
   - `exclude_patterns` (list[str]): Patrones regex para excluir URLs (ej: `/wp-admin/`, `/wp-json/`, `?s=`)
   - `cdn_patterns` (list[str]): Patrones de CDN conocidos (precargados con defaults)
   - `download_images` (bool, default: True)
   - `download_css` (bool, default: True)
   - `download_js` (bool, default: True)
   - `download_fonts` (bool, default: True)
   - **Auth**:
     - `auth_method` (str, opcional): `"login"` | `"cookies"` | `null`
     - `wp_username` (str, opcional): Usuario WP (para method=login)
     - `wp_password` (str, opcional): Contraseña WP (para method=login)
     - `cookies_file` (str, opcional): Ruta a archivo de cookies Netscape/JSON (para method=cookies)
   - **JS Rendering**:
     - `use_playwright` (bool, default: False): Activar rendering JS
   - **Optimización de imágenes**:
     - `optimize_images` (bool, default: False)
     - `image_quality` (int, default: 85): Calidad JPEG/WebP (1-100)
     - `convert_to_webp` (bool, default: False)
   - **Upload**:
     - `upload_to` (str, opcional): `"git"` | `"s3"` | `"gcs"` | `"azure"` | `null`
     - `upload_config` (dict, opcional): Credenciales y config del destino elegido

### Fase 2: Core — Filtro y utilidades

3. **Implementar `utils/url_utils.py`** — Funciones puras para:
   - `normalize_url(url, base)`: Resolver URLs relativas a absolutas usando `urllib.parse.urljoin`
   - `url_to_filepath(url, base_domain)`: Convertir URL a ruta de archivo local (ej: `/page/about/` → `page/about/index.html`)
   - `is_same_domain(url, target_domain)`: Verificar si una URL pertenece al dominio objetivo
   - `clean_url(url)`: Remover query params de tracking (utm_*, fbclid, etc.)

4. **Implementar `core/resource_filter.py`** — Determinar si un recurso es local o CDN:
   - Lista de CDN conocidos: `cdnjs.cloudflare.com`, `cdn.jsdelivr.net`, `ajax.googleapis.com`, `fonts.googleapis.com`, `unpkg.com`, `stackpath.bootstrapcdn.com`, etc.
   - Función `is_cdn_resource(url, target_domain, cdn_patterns)` → bool
   - Función `classify_resource(url)` → enum: LOCAL, CDN, EXTERNAL

5. **Implementar `utils/file_utils.py`**:
   - `save_file(content, filepath)`: Guardar contenido (bytes o str) creando directorios necesarios
   - `sanitize_filename(name)`: Limpiar caracteres inválidos para Windows/Linux

### Fase 3: Core — Autenticación y Rendering

6. **Implementar `core/auth.py`** — Autenticación WordPress con dos modos:
   - **Modo login**: Clase `WPLoginAuth` que hace POST a `/wp-login.php` con user/password, captura cookies de sesión (`wordpress_logged_in_*`, `wordpress_sec_*`), y las inyecta en la sesión de requests
   - **Modo cookies**: Clase `CookieFileAuth` que lee archivo de cookies (formato Netscape txt o JSON), parsea y carga en `requests.Session` o `aiohttp.CookieJar`
   - Interfaz común `BaseAuth` con método `apply(session)` que ambas clases implementan
   - Validación de sesión: hacer GET a `/wp-admin/` post-login y verificar que no redirige a login

7. **Implementar `core/renderer.py`** — Rendering JavaScript con Playwright:
   - Clase `PlaywrightRenderer` que lanza browser headless
   - `render_page(url, cookies=None)` → HTML completo después de ejecutar JS
   - Espera a `networkidle` o timeout configurable
   - Soporte para inyectar cookies de autenticación al contexto del browser
   - Cleanup automático de instancias del browser
   - Fallback: si Playwright no está instalado, log warning y usar HTML sin rendering

### Fase 4: Core — Crawler y Downloader

8. **Implementar `core/crawler.py`** — Motor de descubrimiento de URLs:
   - Clase `Crawler` con cola BFS de URLs por visitar
   - `crawl(start_url)` → genera URLs descubiertas iterativamente
   - Parsea HTML con BeautifulSoup para extraer:
     - Links: `<a href>`, `<link href>` (CSS)
     - Recursos: `<img src>`, `<img srcset>`, `<script src>`, `<video src>`, `<source src>`
     - CSS inline: `url()` dentro de `<style>` tags y atributos `style=""`
   - Respeta `max_depth` configurado
   - Skip automático de: `wp-admin`, `wp-login`, `wp-json`, feeds RSS, parámetros de búsqueda
   - Set de URLs visitadas para evitar duplicados
   - Parsea `sitemap.xml` si existe como fuente adicional de URLs
   - Soporte async con `aiohttp` cuando concurrency > 1
   - Logging de progreso (URLs encontradas, descargadas, errores)
   - Si `use_playwright=True`, usa renderer para obtener HTML

9. **Implementar `core/downloader.py`** — Descarga de contenido:
   - Clase `Downloader` que recibe config
   - `download_page(url)` → HTML string + status code
   - `download_resource(url)` → bytes (para imágenes, CSS, JS, fonts)
   - Rate limiting: respeta `delay` configurado
   - Manejo de errores: retry con backoff exponencial (max 3 intentos)
   - Headers configurables (User-Agent, Accept, etc.)
   - Soporte para sesión persistente (cookies, keep-alive vía `requests.Session`)
   - Integración con `core/auth.py`: aplica autenticación a la sesión si está configurada
   - Timeout configurable (default 30s)

### Fase 5: Core — Reescritura de URLs y Optimización

10. **Implementar `core/url_rewriter.py`** — Transformación de URLs en HTML y CSS:
    - `rewrite_html(html, page_url, config)` → HTML con URLs reescritas
      - Reescribir `href`, `src`, `srcset`, `action`, `data-*` attributes
      - Para recursos CDN: mantener URL original (no descargar, no reescribir)
      - Para recursos locales descargados: apuntar a ruta local
      - Manejar `<link rel="canonical">` y meta tags OpenGraph
    - `rewrite_css(css_content, css_url, config)` → CSS con `url()` reescritas
      - Regex para encontrar `url(...)` en CSS
      - Reescribir solo URLs locales, dejar CDN intactas
    - Lógica de reescritura:
      - Si `new_domain`: reemplazar dominio original → nuevo dominio
      - Si `use_relative_paths`: calcular ruta relativa desde la ubicación del archivo actual al recurso

11. **Implementar `core/image_optimizer.py`** — Optimización de imágenes (opcional):
    - Clase `ImageOptimizer` que usa Pillow
    - `optimize(image_bytes, filename, config)` → bytes optimizados
    - Compresión JPEG/PNG con calidad configurable (`image_quality`)
    - Conversión a WebP si `convert_to_webp=True` (actualiza extensión y referencias en HTML/CSS)
    - Skip de formatos no soportados (SVG, GIF animado)
    - Preservar imágenes ya pequeñas (umbral configurable)

### Fase 6: Orquestación

12. **Implementar `main.py`** — CLI con argparse:
    - Argumentos: `--url`, `--config` (ruta a JSON), `--output`, `--new-domain`, `--relative-paths`, `--depth`, `--concurrency`, `--delay`, `--auth-method`, `--wp-user`, `--wp-pass`, `--cookies-file`, `--playwright`, `--optimize-images`, `--upload-to`
    - CLI args sobreescriben valores del config file
    - Flujo: validar config → autenticación → iniciar crawler → descargar + reescribir → optimizar imágenes → guardar → upload
    - Progress bar con contador de URLs procesadas
    - Resumen final: total páginas, recursos descargados, errores, tamaño total

13. **Implementar orquestador principal** (en `core/scraper.py`):
    - Función `scrape_site(config, progress_callback=None)` que coordina todo el flujo:
      1. Crear directorio de salida `/webs/{dominio}/`
      2. Inicializar autenticación si configurada
      3. Opcionalmente parsear sitemap.xml
      4. Iniciar crawl BFS desde URL raíz
      5. Por cada página: descargar HTML (opcionalmente con Playwright) → extraer recursos → descargar recursos locales → optimizar imágenes → reescribir URLs → guardar
      6. Mantener registro de recursos ya descargados (evitar duplicados)
      7. `progress_callback` para reportar progreso a la API/GUI
      8. Al finalizar: ejecutar upload si configurado
      9. Generar log/resumen al finalizar
    - Retorna objeto con estadísticas (para uso desde API)

### Fase 7: Uploaders

14. **Implementar `uploaders/git_uploader.py`**:
    - Clase `GitUploader` que usa `gitpython`
    - Config: `repo_url`, `branch`, `commit_message`, `credentials`
    - Flujo: init/clone repo → copiar webs/{dominio} → add → commit → push
    - Soporte para HTTPS y SSH

15. **Implementar `uploaders/s3_uploader.py`**:
    - Clase `S3Uploader` que usa `boto3`
    - Config: `bucket`, `prefix`, `region`, `aws_access_key_id`, `aws_secret_access_key`
    - Upload recursivo del directorio con content-type correcto por extensión
    - Opción de hacer el bucket público (para static hosting)

16. **Implementar `uploaders/gcs_uploader.py`**:
    - Clase `GCSUploader` que usa `google-cloud-storage`
    - Config: `bucket`, `prefix`, `credentials_file`
    - Upload recursivo con content-type

17. **Implementar `uploaders/azure_uploader.py`**:
    - Clase `AzureUploader` que usa `azure-storage-blob`
    - Config: `container`, `connection_string` o `account_name` + `account_key`
    - Upload recursivo con content-type

18. **Implementar `uploaders/__init__.py`** — Factory:
    - `get_uploader(upload_to, upload_config)` → instancia del uploader correcto
    - Interfaz común `BaseUploader` con método `upload(source_dir)`

### Fase 8: API REST + Persistencia

19. **Implementar `db.py`** — Persistencia SQLite:
    - Tabla `jobs`: id, url, config_json, status, progress, total_pages, total_resources, errors, created_at, completed_at, output_dir
    - Funciones: `create_job()`, `update_job()`, `get_job()`, `list_jobs()`, `delete_job()`
    - Auto-creación de la DB al iniciar

20. **Implementar `api.py`** — FastAPI server:
    - `POST /scrape` — Recibe config JSON, crea job en SQLite, inicia scraping en background, retorna job_id
    - `GET /status/{job_id}` — Estado del job (pending, running, completed, failed) + progreso
    - `GET /jobs` — Lista de jobs con paginación
    - `DELETE /jobs/{job_id}` — Cancelar job en ejecución
    - `GET /download/{job_id}` — Descargar sitio generado como ZIP
    - CORS habilitado para el frontend Vue
    - Jobs se ejecutan en background con `asyncio.create_task`
    - `progress_callback` actualiza SQLite en tiempo real

### Fase 9: Frontend (Vue 3 SPA)

21. **Scaffold frontend Vue 3 + Vite** — `frontend/`
    - Vue Router para navegación entre vistas
    - Axios para comunicación con la API
    - CSS ligero (Tailwind CSS o CSS vanilla)

22. **Vista `Dashboard.vue`** — Página principal:
    - Lista de jobs recientes con estado (badges de color)
    - Botón "Nuevo Scrape" que navega a NewScrape
    - Auto-refresh cada 5s para jobs en progreso

23. **Vista `NewScrape.vue`** — Formulario de configuración:
    - Campos para URL, nuevo dominio, profundidad, concurrencia, delay
    - Sección colapsable de autenticación (login o cookies)
    - Toggles para: Playwright, optimización de imágenes, WebP
    - Selector de destino de upload (ninguno, Git, S3, GCS, Azure) con campos dinámicos
    - Botón "Iniciar Scraping" que hace POST a la API

24. **Vista `JobDetail.vue`** — Detalle de un job:
    - Barra de progreso en tiempo real (polling GET /status/{id})
    - Log de páginas descargadas
    - Estadísticas: páginas, recursos, errores, tamaño
    - Botón "Descargar ZIP" cuando completado
    - Botón "Cancelar" si está en ejecución

25. **Componentes compartidos**: `JobCard.vue`, `ProgressBar.vue`, `ConfigForm.vue`

### Fase 10: Polish

26. **Crear `config.example.json`** — Ejemplo documentado con todos los campos incluyendo auth, Playwright, imágenes, upload
27. **Crear `README.md`** — Documentación completa: instalación, uso CLI, uso API, uso GUI, configuración, uploaders
28. **Crear `.gitignore`** — Ignorar `webs/`, `__pycache__/`, `.env`, `*.pyc`, `node_modules/`, `frontend/dist/`, `*.db`

---

## Relevant files (todos nuevos, proyecto vacío)

- `main.py` — Entry point CLI, argparse, orquestación
- `api.py` — FastAPI endpoints + CORS + background jobs
- `config.py` — Modelo Pydantic de configuración (todos los parámetros)
- `db.py` — SQLite: tabla jobs, CRUD operations
- `core/scraper.py` — Orquestador principal `scrape_site()`
- `core/crawler.py` — Motor BFS de descubrimiento de URLs, parsing HTML
- `core/downloader.py` — HTTP client con retry, rate limiting, sesión, auth
- `core/url_rewriter.py` — Reescritura de URLs en HTML (BeautifulSoup) y CSS (regex)
- `core/resource_filter.py` — Clasificación CDN vs local
- `core/auth.py` — Autenticación WP: login automático + importar cookies
- `core/renderer.py` — Rendering JS con Playwright headless
- `core/image_optimizer.py` — Compresión/conversión imágenes con Pillow
- `uploaders/__init__.py` — Factory + BaseUploader interface
- `uploaders/git_uploader.py` — Push a Git repo con gitpython
- `uploaders/s3_uploader.py` — Upload a AWS S3 con boto3
- `uploaders/gcs_uploader.py` — Upload a GCS con google-cloud-storage
- `uploaders/azure_uploader.py` — Upload a Azure Blob con azure-storage-blob
- `utils/url_utils.py` — Normalización, conversión URL→filepath, limpieza
- `utils/file_utils.py` — Guardado de archivos, sanitización de nombres
- `frontend/` — Vue 3 SPA completa (Dashboard, NewScrape, JobDetail)
- `requirements.txt` — Dependencias Python
- `config.example.json` — Ejemplo de configuración
- `.gitignore` — Archivos ignorados
- `README.md` — Documentación completa

---

## Verification

1. **Test básico**: Ejecutar `python main.py --url https://ejemplo-wp.com --depth 1` → verificar que se crea `/webs/ejemplo-wp.com/` con HTML válido y recursos locales descargados
2. **Test CDN**: Verificar que recursos CDN (jQuery, Google Fonts) mantienen URLs originales en el HTML generado
3. **Test reescritura de dominio**: Usar `--new-domain nuevo.com` → verificar que no quedan referencias al dominio original
4. **Test autenticación login**: `--auth-method login --wp-user admin --wp-pass xxx` → verificar que descarga páginas protegidas
5. **Test autenticación cookies**: `--auth-method cookies --cookies-file cookies.txt` → verificar que funciona con cookies exportadas
6. **Test Playwright**: `--playwright` → verificar que páginas con lazy-loading descargan todo el contenido
7. **Test optimización imágenes**: `--optimize-images --convert-to-webp` → verificar que imágenes pesan menos y son .webp
8. **Test upload Git**: `--upload-to git` → verificar push exitoso al repo configurado
9. **Test upload S3**: `--upload-to s3` → verificar archivos en bucket con content-type correcto
10. **Test API**: `python api.py` → `POST /scrape` + `GET /status/{id}` → verificar progreso y completado en SQLite
11. **Test GUI**: `cd frontend && npm run dev` → crear job desde formulario, ver progreso en tiempo real, descargar ZIP
12. **Test profundidad**: Con `--depth 1` verificar que solo descarga la página raíz y sus recursos directos
13. **Test concurrencia**: Comparar `--concurrency 1` vs `--concurrency 3` (más rápido sin errores)
14. **Abrir HTMLs en navegador**: Los archivos generados deben verse correctamente con estilos y sin links rotos

---

## Scope boundaries

**Incluido:**
- Crawling completo de sitios WordPress (públicos y protegidos)
- Autenticación WP: login automático y/o importar cookies
- Rendering JavaScript con Playwright (opcional)
- Descarga de HTML, CSS, JS, imágenes, fonts locales
- Optimización/compresión de imágenes con Pillow (opcional)
- Conversión a WebP (opcional)
- Reescritura de URLs (dominio + relativas)
- Filtro CDN inteligente con patrones configurables
- CLI + config file + API REST + GUI (Vue 3 SPA)
- Concurrencia configurable
- Persistencia de jobs en SQLite
- Subida automática a Git, AWS S3, GCS, Azure Blob Storage
- Descarga como ZIP desde la API
- Logging y resumen de ejecución
