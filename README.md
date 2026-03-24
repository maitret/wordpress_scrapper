# WP Scrapper

Convierte sitios WordPress en HTML estático, descargando todos los recursos locales y omitiendo los CDN.

## Características

- **Crawling BFS** con soporte de `sitemap.xml` y profundidad configurable
- **Descarga selectiva** de imágenes, CSS, JS, fuentes (omite CDN)
- **Reescritura de URLs** — rutas relativas o cambio de dominio
- **Autenticación** — login WP (`wp-login.php`) o importar cookies (Netscape/JSON)
- **Renderizado JS** — Playwright headless para sitios con contenido dinámico
- **Optimización de imágenes** — compresión y conversión a WebP con Pillow
- **Subida remota** — Git, Amazon S3, Google Cloud Storage, Azure Blob Storage
- **3 modos de uso** — CLI, API REST (FastAPI) y GUI web (Vue 3)
- **Persistencia** — SQLite para el seguimiento de jobs desde la API

## Requisitos

- Python 3.10+
- Node.js 18+ (solo para el frontend)

## Instalación

```bash
# Clonar el repositorio
git clone <repo-url>
cd WP_Scrapper/HTML

# Instalar dependencias Python
pip install -r requirements.txt

# (Opcional) Instalar Playwright si necesitas renderizado JS
playwright install chromium

# (Opcional) Instalar el frontend
cd frontend
npm install
cd ..
```

## Uso — CLI

```bash
# Scrape básico
python main.py --url https://example.com

# Con archivo de configuración
python main.py --config config.example.json

# Opciones avanzadas
python main.py --url https://example.com \
  --output ./webs \
  --depth 5 \
  --concurrency 3 \
  --delay 0.5 \
  --relative-paths \
  --optimize-images \
  --image-quality 80 \
  --convert-to-webp \
  --verbose

# Con autenticación por login
python main.py --url https://example.com \
  --auth-method login \
  --wp-user admin \
  --wp-pass secret

# Con cookies exportadas
python main.py --url https://example.com \
  --auth-method cookies \
  --cookies-file cookies.txt

# Con renderizado JS
python main.py --url https://example.com --playwright

# Con subida a S3
python main.py --url https://example.com \
  --upload-to s3 \
  --config config_with_s3.json
```

### Parámetros CLI

| Parámetro | Descripción | Default |
|---|---|---|
| `--url, -u` | URL del sitio WordPress | — |
| `--config, -c` | Archivo JSON de configuración | — |
| `--output, -o` | Directorio de salida | `./webs` |
| `--new-domain` | Reemplazar dominio original | — |
| `--relative-paths` | Convertir URLs a rutas relativas | `true` |
| `--depth` | Profundidad máxima (0 = ilimitada) | `0` |
| `--concurrency` | Descargas simultáneas | `1` |
| `--delay` | Pausa entre peticiones (segundos) | `1.0` |
| `--auth-method` | `login` o `cookies` | — |
| `--wp-user` | Usuario WordPress | — |
| `--wp-pass` | Contraseña WordPress | — |
| `--cookies-file` | Ruta al archivo de cookies | — |
| `--playwright` | Activar renderizado JS | `false` |
| `--optimize-images` | Comprimir imágenes | `false` |
| `--image-quality` | Calidad de compresión (1–100) | `85` |
| `--convert-to-webp` | Convertir imágenes a WebP | `false` |
| `--upload-to` | `git`, `s3`, `gcs` o `azure` | — |
| `--verbose, -v` | Logging detallado | `false` |

## Uso — API REST

```bash
# Iniciar el servidor
python api.py
# O con uvicorn directamente
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/scrape` | Iniciar un nuevo job de scraping |
| `GET` | `/status/{job_id}` | Estado y progreso de un job |
| `GET` | `/jobs` | Listar todos los jobs |
| `DELETE` | `/jobs/{job_id}` | Eliminar un job y sus archivos |
| `GET` | `/download/{job_id}` | Descargar el sitio como ZIP |

### Ejemplo con curl

```bash
# Iniciar scrape
curl -X POST http://localhost:8000/scrape \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "concurrency": 3}'

# Consultar estado
curl http://localhost:8000/status/abc123def456

# Listar jobs
curl http://localhost:8000/jobs

# Descargar resultado
curl -O http://localhost:8000/download/abc123def456
```

## Uso — GUI Web (Vue 3)

```bash
# Terminal 1: iniciar API
python api.py

# Terminal 2: iniciar frontend
cd frontend
npm run dev
```

Abrir `http://localhost:3000` en el navegador.

La GUI permite:
- Crear nuevos scrapes con formulario visual
- Ver el progreso en tiempo real
- Descargar el resultado como ZIP
- Gestionar el historial de jobs

## Configuración JSON

Copiar `config.example.json` y editar según necesidades. Los parámetros CLI sobreescriben los valores del archivo JSON.

```bash
cp config.example.json mi_config.json
# Editar mi_config.json
python main.py --config mi_config.json --verbose
```

## Estructura de salida

```
webs/
└── example.com/
    ├── index.html
    ├── about/
    │   └── index.html
    ├── blog/
    │   ├── index.html
    │   └── mi-post/
    │       └── index.html
    └── wp-content/
        ├── themes/
        │   └── theme-name/
        │       ├── style.css
        │       └── js/
        ├── uploads/
        │   └── 2024/
        │       └── image.jpg
        └── plugins/
            └── plugin-name/
                └── css/
```

## Estructura del proyecto

```
HTML/
├── main.py              # CLI entry point
├── api.py               # FastAPI REST API
├── db.py                # SQLite persistence
├── config.py            # Pydantic config models
├── config.example.json  # Example configuration
├── requirements.txt     # Python dependencies
├── core/
│   ├── auth.py          # WP login + cookies auth
│   ├── crawler.py       # BFS crawler + sitemap parser
│   ├── downloader.py    # Sync + async HTTP clients
│   ├── image_optimizer.py  # Pillow compression/WebP
│   ├── renderer.py      # Playwright JS rendering
│   ├── resource_filter.py  # CDN/local classification
│   ├── scraper.py       # Main orchestrator
│   └── url_rewriter.py  # HTML/CSS URL rewriting
├── utils/
│   ├── file_utils.py    # File I/O helpers
│   └── url_utils.py     # URL parsing/normalization
├── uploaders/
│   ├── __init__.py      # Base class + factory
│   ├── git_uploader.py  # GitPython uploader
│   ├── s3_uploader.py   # boto3 S3 uploader
│   ├── gcs_uploader.py  # GCS uploader
│   └── azure_uploader.py # Azure Blob uploader
└── frontend/            # Vue 3 + Vite SPA
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── main.js
        ├── App.vue
        ├── router.js
        ├── api.js
        ├── style.css
        └── views/
            ├── Dashboard.vue
            ├── NewScrape.vue
            └── JobDetail.vue
```

## Licencia

Este proyecto está licenciado bajo [Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0)](https://creativecommons.org/licenses/by-nc-nd/4.0/).

- **BY** — Se debe dar crédito al autor original.
- **NC** — No se permite uso comercial.
- **ND** — No se permiten obras derivadas.
