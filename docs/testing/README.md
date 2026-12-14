# Pruebas

## 1. Resumen

| Suite | Herramienta | Ubicación | Resultado actual |
|---|---|---|---|
| Backend: unitarias, concurrencia y contrato OpenAPI | pytest | `backend/tests/unit/` | **302 pruebas pasan** |
| Frontend: lógica de carrito, reservas y edición de recintos | Vitest | `frontend/src/utils/*.test.js` | **26 pruebas pasan** |
| Concurrencia y carga contra la API real | k6 | `tests/performance/reservation.js` | Ejecución manual (ver §4) |
| Compilación de producción del frontend | Vite | — | Compila sin errores |

```bash
docker compose exec api python -m pytest tests/unit -q
docker compose exec frontend npx vitest run
docker compose exec frontend npm run build
```

> Las pruebas de backend usan dobles en memoria de MongoDB y Redis (`MagicMock` y colecciones falsas), pero al
> importar la aplicación arranca su ciclo de vida, que conecta a MongoDB y Redis. Dentro de
> Docker Compose eso funciona tal cual; fuera de él hay que definir `MONGO_URI` y `REDIS_URI`
> hacia instancias accesibles.

## 2. Qué cubre el backend

| Archivo | Cubre |
|---|---|
| `test_auth.py` | Registro con hash, correo duplicado, login con sesión Redis, credenciales erróneas, logout |
| `test_venues.py` | Recintos teatro, estadio y comedia; secciones duplicadas; capacidad inválida; permisos |
| `test_organizers.py` | NIT duplicado, comisión fuera de rango, permisos, organizador inexistente |
| `test_events.py` | Evento con funciones y precios, validaciones, cancelación, filtros, **caché `event:*` (miss → hit) e invalidación al publicar, editar y vender** |
| `test_reservations.py` | Disponibilidad, reserva y cancelación, silla repetida, **20 hilos sobre la misma silla → 1 éxito**, zona general atómica, silla inexistente, expiración, listado por estado y rol |
| `test_orders.py` | Pago, idempotencia (misma orden al repetir), reserva expirada o ajena |
| `test_tickets.py` | Emisión con firma HMAC y QR (una boleta por cupo en zona general), Mis boletas con datos del evento, validación aceptada, ya usada, firma alterada, devuelta o anulada, **validaciones simultáneas → 1 éxito** |
| `test_refunds.py` | Aprobación que libera el cupo y reembolsa la orden, rechazo, política `sin_devolucion`, boleta usada, solicitud duplicada |
| `test_batches.py` | Lotes de ampliación, nueva sección y nueva función con factura; sección inválida |
| `test_reports.py` | Los 13 reportes: forma de cada pipeline de agregación, filtros (R-03, R-07), caché hit/miss e invalidación |
| `test_openapi.py` | Cada endpoint documentado: resumen y descripción en español, esquema de respuesta, errores, 401 en rutas protegidas, campos y tags descritos |

## 3. Verificaciones manuales realizadas

Se ejecutaron con Docker Compose levantado y los datos del seed.

| Verificación | Resultado |
|---|---|
| 20 reservas simultáneas de la misma silla, repartidas entre `:8000` y `:8001` | 1 × `201`, 19 × `409` |
| Token emitido por `:8000` usado en `:8001` | Aceptado (sesión compartida en Redis) |
| Reportes R-01, R-02, R-05 y R-10: resultado de la agregación vs. cálculo anterior en Python | Idénticos en 9 de 9 casos |
| `GET /events` y `GET /reports/*` dos veces seguidas | `X-Cache: miss` y luego `hit`; TTL 300 s |
| Venta después de consultar un reporte | Se borran `report:*` y `event:*`; la siguiente consulta es `miss` |
| Pago repetido con la misma `idempotencyKey` | `201` y luego `200` con la misma orden |
| Código de boleta con firma alterada | `422` y el intento queda registrado en `validaciones` |
| Reserva vencida | Pasa a `expirada` y su silla vuelve a estar libre |
| 105 solicitudes seguidas a la misma ruta | 100 aceptadas, 5 rechazadas con `429` |
| Seed ejecutado dos veces seguidas | Sin errores |
| `sync_postgres.py` | Mismos conteos que MongoDB; R-09 da el mismo resultado en SQL y en MongoDB |
| Segunda boleta vigente para la misma silla en PostgreSQL | Rechazada por el índice único parcial |
| Esquema OpenAPI | Válido según `openapi-spec-validator` (OpenAPI 3.1) |

## 4. Concurrencia con k6

El script hace que 20 usuarios virtuales pidan **la misma silla** durante 30 segundos.

```bash
k6 run tests/performance/reservation.js                                  # instancia 1
k6 run -e BASE_URL=http://localhost:8001 tests/performance/reservation.js # instancia 2
k6 run -e SEAT=NORTE-2-10 tests/performance/reservation.js                # otra silla
```

| Métrica | Significado | Esperado |
|---|---|---|
| `reservations_created` | Respuestas `201` | **≤ 1** (umbral del script) |
| `seat_conflicts` | Respuestas `409`: silla bloqueada | El resto |
| `rate_limited` | Respuestas `429`: se superaron 100 solicitudes por minuto | Aparecen después de las primeras 100 |
| `unexpected_status` | Cualquier otro código | **0** (umbral del script) |
| `http_req_duration` p(95) | Latencia | Informar en el reporte |

Para medir solo la concurrencia sin el límite de solicitudes, sube `RATE_LIMIT_REQUESTS` en
`.env` (por ejemplo, a `100000`) y ejecuta `docker compose up -d api api-2`.

La silla queda reservada 10 minutos después de la prueba. Para repetirla de inmediato usa
otra silla con `-e SEAT=...`.

## 5. Pendiente

- Comparación de rendimiento formal (tiempos, solicitudes por segundo, errores) con y sin
  caché Redis y frente a PostgreSQL, con su reporte.
- Capturas de pantalla de evidencia de los módulos 2 a 4 (ver la
  [matriz de trazabilidad](../traceability/MATRIZ_TRAZABILIDAD.md)).
- Pruebas end-to-end del frontend en navegador (la carpeta `tests/e2e/` está vacía).

Registro detallado de las pruebas del módulo 1: [EVIDENCIAS_INTEGRANTE_1.md](EVIDENCIAS_INTEGRANTE_1.md).
