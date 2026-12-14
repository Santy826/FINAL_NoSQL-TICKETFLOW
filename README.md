# TicketFlow

Plataforma de venta de boletería para eventos construida sobre **MongoDB** y **Redis**.
El sistema vende un recurso que existe una sola vez y expira: **la silla de una función**.
Por eso el foco está en impedir la doble venta, incluso con varias instancias de la API
atendiendo a la vez.

| Capa | Tecnología |
|---|---|
| API | Python 3.12, FastAPI, Pydantic, documentación OpenAPI/Swagger |
| Base de datos | MongoDB 7 (documentos, índices parciales, agregaciones) |
| Concurrencia y caché | Redis 7 (bloqueos `SET NX`, scripts Lua, TTL, caché, sesiones) |
| Frontend | React 18 + Vite (mapa de sillas SVG, carrito, QR, reportes) |
| Comparación | PostgreSQL 16 con un modelo relacional equivalente |
| Despliegue | Docker Compose: 2 instancias de API, MongoDB, Redis, PostgreSQL y frontend |

## Funcionalidades

- **Recintos genéricos:** secciones numeradas (filas y sillas), de mesas o generales, sin cambiar el código.
- **Eventos y funciones** con precios por sección, publicados con caché Redis de 5 minutos.
- **Mapa interactivo** de sillas y zonas (2D/3D, zoom, estados en tiempo real).
- **Reservas de 10 minutos** con bloqueo distribuido en Redis y expiración automática.
- **Pago idempotente**: repetir el pago no crea otra orden.
- **Boletas con QR** y código firmado con HMAC; validación en puerta que acepta cada boleta una sola vez.
- **Devoluciones** (reembolso o cambio de función) y **lotes** de cupos con factura.
- **13 reportes** (R-01 a R-13) con agregaciones de MongoDB y caché Redis.
- **Estados de reserva** (activa, pagada, cancelada, expirada) visibles en el frontend.

## Inicio rápido

```bash
cp .env.example .env                                   # en PowerShell: Copy-Item .env.example .env
docker compose up -d --build --wait                    # 6 servicios, espera a que estén sanos
docker compose exec api python scripts/seed.py         # datos de ejemplo
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Swagger (instancia 1 / 2) | http://localhost:8000/docs · http://localhost:8001/docs |
| ReDoc | http://localhost:8000/redoc |

Usuario administrador del seed: `admin@ticketflow.com` / `Admin123!`.
Los compradores se registran desde el frontend (**Mis boletas → Crear cuenta**).

La guía completa, con solución de problemas, está en [docs/installation](docs/installation/README.md).

## Documentación

| Documento | Contenido |
|---|---|
| [Instalación](docs/installation/README.md) | Requisitos, variables de entorno, arranque, datos, pruebas y problemas comunes |
| [Arquitectura](docs/architecture/README.md) | Capas, módulos, despliegue y flujos de compra, validación y devolución |
| [Base de datos](docs/database/README.md) | Decisiones NoSQL, colecciones, índices, agregaciones y modelo PostgreSQL |
| [Redis](docs/redis/README.md) | Claves, TTL, bloqueos, scripts Lua, caché e invalidación |
| [Seguridad](docs/security/README.md) | Autenticación, roles, firmas, límites de solicitudes y limitaciones conocidas |
| [API](docs/api/README.md) | Resumen de endpoints (la referencia completa está en Swagger) |
| [Pruebas](docs/testing/README.md) | Suites automatizadas, concurrencia y rendimiento |
| [Guía de demostración](docs/demo/README.md) | Guion paso a paso para presentar el sistema |
| [Trazabilidad](docs/traceability/MATRIZ_TRAZABILIDAD.md) | Requisitos ↔ endpoints ↔ pruebas ↔ evidencias |

## Estructura del repositorio

```
backend/            API FastAPI
  app/api/          rutas, dependencias (auth, roles) y documentación OpenAPI
  app/services/     reglas de negocio (reservas, pagos, boletas, reportes...)
  app/repositories/ acceso a MongoDB
  app/schemas/      modelos Pydantic de entrada y salida
  app/core/         configuración, conexión a MongoDB/Redis, índices, seguridad
  tests/unit/       pruebas pytest (incluye concurrencia de reservas con 20 hilos)
frontend/           React + Vite: mapa de sillas, carrito, boletas, reservas, reportes, administración
scripts/            seed.py, sync_postgres.py y esquema relacional (postgres/schema.sql)
tests/performance/  pruebas de carga k6
docs/               documentación técnica y evidencias
```

## Pruebas

```bash
docker compose exec api python -m pytest tests/unit -q   # backend
docker compose exec frontend npx vitest run              # frontend
```

## Reglas del proyecto

- No subir secretos: `.env` está en `.gitignore`; solo se versiona `.env.example`.
- Mantener la separación rutas → servicios → repositorios.
- Toda ruta nueva debe tener resumen, descripción, esquema de respuesta y errores documentados
  (lo verifica `tests/unit/test_openapi.py`).
