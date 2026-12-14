# Instalación y ejecución

## 1. Requisitos

| Herramienta | Versión | Para qué |
|---|---|---|
| Docker Desktop (con Docker Compose v2) | reciente | Ejecutar los 6 servicios |
| Git | cualquiera | Clonar el repositorio |
| k6 *(opcional)* | 0.50+ | Pruebas de carga en `tests/performance/` |

No hace falta instalar Python, Node, MongoDB ni Redis en el equipo: todo corre en contenedores.

Puertos que deben estar libres: **8000, 8001, 5173, 27017, 6379, 5432**. Si alguno está
ocupado, cámbialo en `.env` (`API_PORT`, `API_2_PORT`, `FRONTEND_PORT`, `MONGO_PORT`,
`REDIS_PORT`, `POSTGRES_PORT`).

## 2. Configuración

```bash
git clone <url-del-repositorio>
cd FINAL_NoSQL-TICKETFLOW
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
```

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `MONGO_URI` / `MONGO_DATABASE` | `mongodb://mongodb:27017` / `ticketflow` | Conexión a MongoDB (nombre del servicio Docker) |
| `REDIS_URI` | `redis://redis:6379/0` | Conexión a Redis |
| `POSTGRES_URI` | `postgresql://ticketflow:ticketflow@postgres:5432/ticketflow_compare` | Solo para `sync_postgres.py` |
| `JWT_SECRET` | valor de ejemplo | Firma de los tokens. **Cámbialo** fuera del entorno local |
| `TICKET_HMAC_SECRET` | valor de ejemplo | Firma de los códigos de boleta. **Cámbialo** fuera del entorno local |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | `100` / `60` | Límite de solicitudes por IP y ruta |
| `API_PORT`, `API_2_PORT`, `FRONTEND_PORT`, ... | 8000, 8001, 5173, ... | Puertos publicados en el equipo |

Valores que no están en `.env.example` y usan su valor por defecto (`app/core/config.py`):
`JWT_EXPIRE_MINUTES=60`, `SESSION_TTL_SECONDS=1800`, `IDEMPOTENCY_TTL_SECONDS=86400`.

> Si cambias un secreto, las sesiones abiertas y las boletas ya emitidas dejan de ser válidas.

## 3. Levantar los servicios

```bash
docker compose up -d --build --wait
docker compose ps
```

`--wait` espera hasta que los *healthchecks* pasen. La primera construcción tarda varios minutos.

| Servicio | Contenedor | Puerto | Estado esperado |
|---|---|---|---|
| `api` | FastAPI, instancia 1 | 8000 | healthy |
| `api-2` | FastAPI, instancia 2 | 8001 | healthy |
| `frontend` | React + Vite | 5173 | running |
| `mongodb` | MongoDB 7 | 27017 | healthy |
| `redis` | Redis 7 | 6379 | healthy |
| `postgres` | PostgreSQL 16 | 5432 | healthy |

El código de `backend/` y `scripts/` se monta como volumen y la API arranca con `--reload`:
los cambios en Python se aplican sin reconstruir. **Sí hay que reconstruir** (`--build`)
cuando cambian las dependencias de `pyproject.toml` o `package.json`.

## 4. Cargar los datos de ejemplo

```bash
docker compose exec api python scripts/seed.py
```

Crea 3 recintos, 2 organizadores, 2 eventos con 3 funciones y el administrador
`admin@ticketflow.com` / `Admin123!`. Ver el detalle en [Base de datos](../database/README.md#5-datos-de-ejemplo).

Opcional, copia para la comparación con PostgreSQL:
```bash
docker compose exec api python scripts/sync_postgres.py
```

## 5. Acceso

| Qué | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Swagger (instancia 1) | http://localhost:8000/docs |
| Swagger (instancia 2) | http://localhost:8001/docs |
| ReDoc | http://localhost:8000/redoc |
| Esquema OpenAPI | http://localhost:8000/openapi.json |
| Estado de la API | http://localhost:8000/ |

**Usar Swagger con autenticación:** ejecuta `POST /api/v1/auth/login`, copia `access_token`,
pulsa **Authorize** y pégalo (sin la palabra `Bearer`).

**Cuentas:** el administrador lo crea el seed. Los compradores y validadores se registran
desde el frontend (**Mis boletas → Crear cuenta**).

## 6. Pruebas

```bash
docker compose exec api python -m pytest tests/unit -q     # backend (pytest)
docker compose exec frontend npx vitest run                # frontend (Vitest)
docker compose exec frontend npm run build                 # compilación de producción
k6 run tests/performance/reservation.js                    # concurrencia sobre :8000 (requiere k6)
k6 run -e BASE_URL=http://localhost:8001 tests/performance/reservation.js
```

Más detalle en [Pruebas](../testing/README.md).

## 7. Operación diaria

| Tarea | Comando |
|---|---|
| Ver logs de la API | `docker compose logs -f api` |
| Detener sin borrar datos | `docker compose down` |
| Volver a cargar el catálogo | `docker compose exec api python scripts/seed.py` |
| **Borrar todos los datos** y empezar de cero | `docker compose down -v` y repetir los pasos 3 y 4 |
| Consola de MongoDB | `docker compose exec mongodb mongosh ticketflow` |
| Consola de Redis | `docker compose exec redis redis-cli` |
| Consola de PostgreSQL | `docker compose exec postgres psql -U ticketflow -d ticketflow_compare` |

> `seed.py` reemplaza recintos, organizadores, eventos y el administrador, pero **no** borra
> reservas, órdenes ni boletas anteriores. Para un estado completamente limpio usa `down -v`.

## 8. Problemas comunes

| Síntoma | Causa | Solución |
|---|---|---|
| `api` no queda *healthy*; el log dice `IndexKeySpecsConflict` | Índice antiguo de un seed anterior en el volumen de MongoDB | `docker compose exec mongodb mongosh ticketflow --eval 'db.boletas.dropIndex("funcionId_1_silla_1")'` y `docker compose restart api api-2` |
| `port is already allocated` | Otro programa usa el puerto | Cambia el puerto en `.env` o cierra el programa |
| `ModuleNotFoundError: psycopg` al sincronizar | Imagen de la API construida antes de agregar la dependencia | `docker compose up -d --build api` |
| `sync_postgres.py` informa filas omitidas | Órdenes o boletas de usuarios borrados al repetir el seed | Es esperado; para evitarlo usa `down -v` antes del seed |
| La base `ticketflow_compare` no tiene tablas | El volumen de PostgreSQL ya existía y no ejecutó el script de inicio | `sync_postgres.py` crea las tablas al ejecutarse |
| El frontend dice "Tu sesión expiró" | La sesión de Redis dura 30 minutos | Vuelve a iniciar sesión |
| Respuestas `429` | Más de 100 solicitudes por minuto a la misma ruta | Espera un minuto o sube `RATE_LIMIT_REQUESTS` |
| El mapa no muestra un cambio | Los datos se cargan al abrir la función | Botón **Actualizar** del mapa |

## 9. Ejecutar sin Docker (opcional)

Necesitas MongoDB 7 y Redis 7 accesibles, Python 3.12 y Node 22.

En PowerShell:

```powershell
# backend
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
$env:MONGO_URI = "mongodb://localhost:27017"
$env:REDIS_URI = "redis://localhost:6379/0"
uvicorn app.main:app --port 8000 --reload

# frontend (otra terminal)
cd frontend
npm install
npm run dev        # usa VITE_API_URL o, si no existe, http://localhost:8000
```
