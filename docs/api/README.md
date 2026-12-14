# API REST (v1)

La **referencia completa** es Swagger, generado desde el código: http://localhost:8000/docs
(también ReDoc en `/redoc` y el esquema en `/openapi.json`). Cada endpoint tiene descripción
en español, roles, esquema de entrada y salida, y errores posibles; `tests/unit/test_openapi.py`
impide que una ruta quede sin documentar.

Este documento es un índice para ubicarse rápido.

## Convenciones

- Prefijo: `/api/v1`. Formato JSON. Fechas ISO 8601.
- Autenticación: cabecera `Authorization: Bearer <access_token>` (obtenido en `POST /auth/login`).
  🔒 = requiere sesión.
- **Errores:** `{"detail": "mensaje"}`. Los errores de validación (`422`) traen en `detail` la
  lista de campos inválidos. `POST /tickets/validate` agrega `validacion` con el intento registrado.

| Código | Significado |
|---|---|
| `400` | Solicitud incoherente |
| `401` | Sin token, token inválido o sesión cerrada |
| `403` | El rol no alcanza o el recurso es de otro usuario |
| `404` | No existe |
| `409` | Conflicto de estado: silla tomada, reserva expirada, duplicado, idempotencia |
| `422` | Datos inválidos o regla de negocio incumplida |
| `429` | Límite de solicitudes superado (incluye `Retry-After`) |
| `503` | MongoDB o Redis no disponibles |

## Endpoints

### Autenticación
| Método | Ruta | Descripción | Acceso |
|---|---|---|---|
| POST | `/auth/register` | Registrar usuario | Público |
| POST | `/auth/login` | Iniciar sesión (JWT + sesión Redis) | Público |
| POST | `/auth/logout` | Cerrar sesión | 🔒 |

### Recintos y organizadores
| Método | Ruta | Descripción | Acceso |
|---|---|---|---|
| GET | `/venues` · `/venues/{id}` | Listar / obtener recintos | 🔒 |
| POST · PATCH · DELETE | `/venues` · `/venues/{id}` | Crear / actualizar / eliminar recinto | administrador |
| GET | `/organizers` · `/organizers/{id}` · `/organizers/{id}/events` | Listar / obtener organizadores y sus eventos | 🔒 |
| POST · PATCH · DELETE | `/organizers` · `/organizers/{id}` | Crear / actualizar / eliminar organizador | administrador |

### Eventos y disponibilidad
| Método | Ruta | Descripción | Acceso |
|---|---|---|---|
| GET | `/events` · `/events/{id}` | Cartelera y detalle (caché Redis, cabecera `X-Cache`) | Público |
| POST | `/events` | Crear evento con funciones | organizador, administrador |
| PATCH | `/events/{id}` · `/cancel` · `/publish` | Editar, cancelar, publicar | organizador, administrador |
| POST | `/events/{id}/shows` | Agregar funciones | organizador, administrador |
| GET | `/shows/{id}/availability` | Capacidad y disponibles por sección | Público |
| GET | `/shows/{id}/seats` | Estado de cada silla (`libre`, `reservada`, `vendida`) | Público |

### Compra
| Método | Ruta | Descripción | Acceso |
|---|---|---|---|
| POST | `/reservations` | Reservar sillas o cupos por 10 minutos | 🔒 |
| GET | `/reservations` | Listar reservas (`alcance=mias\|todas`, `estado`, `funcion_id`) | 🔒 (`todas`: organizador, administrador) |
| GET · DELETE | `/reservations/{id}` | Obtener / cancelar una reserva propia | 🔒 |
| POST | `/orders` | Pagar una reserva (idempotente) | comprador, administrador |
| GET | `/orders/{id}` · `/users/{id}/orders` | Orden y órdenes de un comprador | 🔒 (propias o administrador) |

### Boletas, devoluciones y lotes
| Método | Ruta | Descripción | Acceso |
|---|---|---|---|
| GET | `/tickets/mine` · `/tickets/{id}` | Mis boletas con QR / una boleta | 🔒 |
| GET | `/tickets/all` | Todas las boletas | administrador, validador |
| POST | `/tickets/validate` | Validar en puerta | validador, administrador |
| POST | `/refunds` | Solicitar reembolso o cambio de función | 🔒 (dueño de la boleta) |
| GET | `/refunds/{id}` | Obtener solicitud | 🔒 |
| PATCH | `/refunds/{id}/approve` · `/reject` | Aprobar / rechazar | organizador (de sus eventos), administrador |
| POST | `/batches` | Crear lote de cupos y su factura | organizador, administrador |
| GET | `/invoices` | Facturas | organizador (las suyas), administrador |

### Reportes (administrador u organizador; caché de 5 min, cabecera `X-Cache`)
| Ruta | Reporte |
|---|---|
| `/reports/occupancy` | R-01 Ocupación por función y sección |
| `/reports/inventory-value` | R-02 Valor del inventario disponible |
| `/reports/sales` | R-03 Boletas vendidas por rango de fechas |
| `/reports/organizers` | R-04 Organizadores y eventos |
| `/reports/show-availability` | R-05 Disponibilidad por evento y función |
| `/reports/buyers-by-age` | R-06 Compradores por rango de edad |
| `/reports/sales-by-type` | R-07 Ventas por tipo de evento |
| `/reports/top-seats` | R-08 Sillas más vendidas |
| `/reports/revenue` | R-09 Ingresos por organizador |
| `/reports/low-sales` | R-10 Eventos próximos con baja venta |
| `/reports/refunds` | R-11 Devoluciones |
| `/reports/fraud-attempts` | R-12 Intentos de fraude |
| `/reports/attendance` | R-13 Asistencia |

`GET /` (fuera del prefijo) informa el estado del servicio.

## Ejemplo: flujo de compra

```http
POST /api/v1/reservations
Authorization: Bearer <token>

{ "funcionId": "fn_rock_01",
  "items": [ { "seccion": "NORTE", "silla": "NORTE-1-12", "cantidad": 1 },
             { "seccion": "ORIENTAL", "cantidad": 2 } ] }
```
→ `201` con `_id`, `estado: "activa"` y `expiraEn` (10 minutos después). Si la silla está
tomada → `409`.

```http
POST /api/v1/orders
Authorization: Bearer <token>

{ "reservaId": "res_7f31a2c0", "idempotencyKey": "pago-res_7f31a2c0-1", "metodoPago": "simulado" }
```
→ `201` con la orden; repetir la misma petición → `200` con la misma orden. Las boletas se
consultan en `GET /api/v1/tickets/mine`.
