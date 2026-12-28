# Buscador de ONGD (IEI)

Proyecto de Integración de Sistemas de Información (**IEI**) para la extracción, limpieza, almacenamiento y búsqueda geográfica de Organizaciones No Gubernamentales para el Desarrollo (**ONGD**) procedentes de tres fuentes:
- **Comunitat Valenciana** (`CSV`)
- **Catalunya** (`XML`)
- **Canarias** (`JSON`)

---

## 🛠️ Stack Tecnológico

| Capa | Tecnología | Función |
| :--- | :--- | :--- |
| **Lenguaje Back-end** | Python 3.12 (`uv`) | Extractores, scraper, wrappers y APIs en un solo lenguaje |
| **Extractores** | `csv`/`pandas` (CV), `lxml` (CAT), `json` (CAN) | Leer cada fuente y producir el formato común, errores y reparaciones |
| **Scraper** | `selenium` (Chrome headless) | Obtener código postal y coordenadas |
| **Respaldo Scraper** | `httpx` (CartoCiudad / Nominatim) | Fallback automático si Selenium falla |
| **Coordenadas** | `pyproj` | Conversión y verificación local `EPSG:25830` a `WGS84` |
| **LLM** | `groq` | Clasificación del ámbito de las entidades de Catalunya |
| **APIs (Carga y Búsqueda)** | `FastAPI` | Endpoints `/carga`, `/almacen`, `/entidades` y OpenAPI en `/docs` |
| **Base de Datos** | `PostgreSQL 17` + `SQLAlchemy 2.0` + `psycopg 3` | Almacén de datos (`provincia`, `localidad`, `entidad`) |
| **Front-end** | `React 19` + `Vite 8` + `TypeScript` | Pantallas de carga del almacén y buscador de entidades |
| **Mapa** | `OpenLayers` (`ol`) | Mapa con las entidades del almacén |

---

## 📁 Estructura del Proyecto

```text
Buscador-ONGD/
├── arrancar-apis.bat           # Arranca la BD y las APIs en Windows
├── apagar-apis.bat             # Apaga las APIs y para la BD en Windows
├── docker-compose.yml          # Contenedor PostgreSQL 17 para el almacén de datos
├── backend/                    # Proyecto Python gestionado con uv
│   ├── pyproject.toml          # Dependencias y configuración de Ruff / Pytest
│   ├── .env.example            # Plantilla de variables de entorno (DB, GROQ_API_KEY)
│   ├── data/                   # Fuentes de datos originales (CSV, XML, JSON)
│   ├── tests/                  # Tests unitarios e integración con pytest
│   └── app/
│       ├── main.py             # Punto de entrada FastAPI y configuración CORS
│       ├── core/               # Configuración, cancelación de cargas y comparación de textos
│       ├── db/                 # Motor y sesiones SQLAlchemy 2.0 + psycopg v3
│       ├── models/             # Modelos del almacén (Provincia, Localidad, Entidad)
│       ├── schemas/            # Esquemas Pydantic (formato común, errores, reparaciones)
│       ├── extractors/         # Extractores por fuente (CV, CAT, CAN)
│       ├── scraper/            # Scraper Selenium + pyproj + respaldos
│       ├── llm/                # Cliente Groq para clasificar ámbito en Catalunya
│       ├── wrappers/           # Lectura de cada fichero de origen (CV, CAT, CAN)
│       └── api/                # APIs de los wrappers y routers de carga y búsqueda
└── frontend/                   # Aplicación React + TypeScript + Vite
    ├── package.json            # Dependencias (React 19, OpenLayers 10, Vite 8)
    ├── vite.config.ts          # Configuración de Vite y proxy hacia FastAPI (:8000)
    └── src/
        ├── components/         # Componentes reutilizables (Mapa OpenLayers, etc.)
        ├── pages/              # Pantallas de Carga y Búsqueda
        ├── services/           # Cliente HTTP hacia la API
        └── types/              # Definiciones TypeScript
```

---

## 🚀 Puesta en Marcha Rápida

### 1. Base de Datos (PostgreSQL)

Levanta el contenedor de PostgreSQL mediante Docker Compose desde la raíz del proyecto:

```powershell
docker compose up -d
```

### 2. Back-end (FastAPI + Python)

#### Atajos en Windows (PowerShell)

Desde la raíz del proyecto, con el `.env` ya creado (punto 1 de abajo):

```powershell
# Libera los puertos 8000-8003, levanta PostgreSQL y arranca las 5 APIs en 4 ventanas
# (carga y búsqueda comparten el puerto 8000)
.\arrancar-apis.bat

# Apaga las 5 APIs y borra la base de datos (el siguiente arranque empieza con el almacén vacío)
.\apagar-apis.bat

# Vacía el almacén (no se puede deshacer; requiere la API de carga encendida)
Invoke-RestMethod -Method Delete -Uri "http://127.0.0.1:8000/almacen"
```

#### Atajos en Git Bash

```bash
# Arrancar
./arrancar-apis.bat

# Apagar
./apagar-apis.bat

# Vaciar el almacén
curl -X DELETE http://127.0.0.1:8000/almacen
```

Por defecto se cargan los ficheros de la demo final (`backend/data/demo_entrega2/`). Para usar otros,
cambia `CV_CSV_PATH`, `CAT_XML_PATH` y `CAN_JSON_PATH` en `backend/.env`.

1. Entra en el directorio `backend/` y crea tu archivo `.env` a partir de la plantilla:
   ```powershell
   cd backend
   Copy-Item .env.example .env
   ```
   *(Recuerda añadir tu `GROQ_API_KEY` en `backend/.env` cuando vayas a usar el clasificador LLM).*

2. Levanta las **APIs de los wrappers** (una por fuente, cada una con su propio `/docs`).
   Los extractores obtienen los datos de ellas, así que deben estar arrancadas antes de cargar:
   ```powershell
   uv run fastapi run app/api/wrapper_cv.py  --port 8001   # Comunitat Valenciana (CSV)
   uv run fastapi run app/api/wrapper_cat.py --port 8002   # Catalunya (XML)
   uv run fastapi run app/api/wrapper_can.py --port 8003   # Canarias (JSON)
   ```
   Las URLs que usan los extractores se configuran con `WRAPPER_CV_URL`, `WRAPPER_CAT_URL`
   y `WRAPPER_CAN_URL` en `backend/.env`.

3. Inicia el servidor de desarrollo de FastAPI usando `uv`:
   ```powershell
   uv run fastapi dev app/main.py
   ```
   - API disponible en: `http://127.0.0.1:8000`
   - Documentación interactiva OpenAPI (Swagger): `http://127.0.0.1:8000/docs`

#### API de búsqueda

`GET /entidades` consulta el almacén integrado para el formulario. Todos sus filtros son
opcionales y se combinan.

| Parámetro | Cómo filtra |
| --- | --- |
| `localidad`, `provincia`, `direccion` | Coincidencia parcial sin distinguir mayúsculas ni tildes. |
| `codigo_postal` | Código exacto de cinco cifras, incluidos los ceros iniciales. |
| `ambito` | Valor del catálogo de ámbitos, como `MAYORES` o `INCLUSION_SOCIAL`. |

`GET /entidades/mapa` devuelve todas las entidades del almacén en una petición inicial.
OpenLayers usa las coordenadas WGS84 (`EPSG:4326`) para los marcadores y gestiona su visibilidad
al desplazar o ampliar el mapa. Las entidades con coordenadas nulas siguen en la respuesta y
el mapa solo dibuja marcadores cuando están disponibles tanto la longitud como la latitud.

```text
GET /entidades?localidad=Sueca&ambito=MAYORES
GET /entidades/mapa
```

Ambas rutas devuelven el identificador, nombre, ámbito, dirección, código postal, localidad,
provincia, coordenadas y datos de contacto de cada entidad. Una búsqueda sin coincidencias o un
almacén vacío devuelven `[]`. El formulario recibe `422` si un filtro es inválido. Ambas rutas
devuelven `503` si el almacén no está disponible.

### 3. Front-end (React + Vite)

En otra terminal, entra en `frontend/` y arranca el servidor de desarrollo:

```powershell
cd frontend
npm install   # solo la primera vez
npm run dev
```
- Aplicación disponible en: `http://localhost:5173` *(con proxy configurado hacia `:8000`)*.

La aplicación se abre en **Carga**. Con el almacén ya cargado, el botón **Ir a la búsqueda** (o el
menú superior) lleva a **Búsqueda**, que tiene dos partes:

- **Formulario**: filtra por localidad, código postal, provincia y tipo, y muestra los resultados
  en una tabla.
- **Mapa**: pide todas las entidades al abrirse. Las que quedan muy juntas se agrupan en un círculo
  con su número y se separan al acercar el zoom. Al pulsar un pin se abre un popup con sus datos.
  Con **Ajustar a la búsqueda** marcado, muestra solo los resultados del formulario y se centra en
  ellos. **Vista general** vuelve a encuadrar todos los pines.
  El fondo es de OpenStreetMap, así que necesita conexión a internet.
