# Redis

Redis cumple cinco funciones en TicketFlow. Todas sus claves tienen TTL: si Redis se
reinicia o pierde datos, MongoDB sigue teniendo el estado definitivo y el sistema se
recupera solo.

| Función | Claves | TTL | Código |
|---|---|---|---|
| Bloqueo de sillas | `lock:silla:{funcionId}:{silla}` | 600 s | `reservation_service.py` |
| Cupos de zonas generales | `cupo:{funcionId}:{seccion}` | 600 s | `reservation_service.py` |
| Copia de la reserva | `reserva:{reservaId}` | 600 s | `reservation_service.py` |
| Idempotencia de pagos | `idem:{clave}` | 86 400 s (24 h) | `order_service.py` |
| Bloqueo de validación | `lock:validacion:{boletaId}` | 5 s | `ticket_service.py` |
| Sesiones | `sesion:{token}` (hash) | 1 800 s (30 min) | `auth_service.py` |
| Límite de solicitudes | `ratelimit:{ip}:{ruta}` | 60 s | `main.py` |
| Caché de reportes | `report:{nombre}:{filtros}` | 300 s | `report_service.py` |
| Caché de eventos | `event:list:{filtros}`, `event:detail:{id}` | 300 s | `report_service.py` |

Los TTL de sesión, idempotencia y límite de solicitudes se configuran en `.env`
(`SESSION_TTL_SECONDS`, `IDEMPOTENCY_TTL_SECONDS`, `RATE_LIMIT_REQUESTS`,
`RATE_LIMIT_WINDOW_SECONDS`).

## 1. Bloqueo distribuido de sillas

```
SET lock:silla:fn_rock_01:NORTE-1-12 <reservaId> NX EX 600
```

- `NX` hace que el `SET` solo funcione si la clave **no existe**. Redis ejecuta los comandos
  uno a la vez, así que de dos solicitudes simultáneas por la misma silla solo una lo logra,
  **aunque lleguen a instancias distintas de la API**. La otra recibe `409`.
- `EX 600` libera la silla sola a los 10 minutos si nadie paga, aunque la API se caiga.
- Si una reserva pide varias sillas y una falla, se deshacen los bloqueos ya tomados.
- Al pagar, el bloqueo se borra: desde ese momento la silla está ocupada por una **boleta**
  y la protege el índice único parcial de MongoDB.
- Al cancelar, expirar o aprobar una devolución, el bloqueo se borra y la silla vuelve a estar libre.

**Prueba realizada:** 20 solicitudes simultáneas por la misma silla repartidas entre `:8000`
y `:8001` → **1 × 201 y 19 × 409**.

## 2. Cupos de zonas generales con Lua

Las zonas generales no tienen sillas: se vende una cantidad. Leer el cupo y luego
descontarlo en dos pasos permitiría sobreventa, así que se hace en **un script Lua**, que
Redis ejecuta de forma atómica:

```lua
-- _GENERAL_DECR_SCRIPT
if redis.call('EXISTS', KEYS[1]) == 0 then
  redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[3])   -- inicializa con lo disponible según MongoDB
end
local remaining = redis.call('DECRBY', KEYS[1], ARGV[2])
if remaining < 0 then
  redis.call('INCRBY', KEYS[1], ARGV[2])               -- no alcanza: revierte
  return -1
end
return remaining
```

`_GENERAL_RESTORE_SCRIPT` devuelve el cupo al cancelar, expirar o aprobar una devolución.
Si el contador vence o se pierde, se reconstruye desde MongoDB (boletas vigentes + reservas activas).

## 3. Idempotencia de pagos

El frontend genera una `idempotencyKey` por intento de pago.

1. Si ya existe una orden con esa clave en MongoDB, se devuelve la misma (`200`).
2. Si no, `SET idem:{clave} "processing" NX EX 86400` marca el pago en curso: un segundo
   clic simultáneo recibe `409` en vez de cobrar dos veces.
3. Al crear la orden, la clave guarda su id. El índice único de `ordenes.idempotencyKey`
   protege el caso extremo en que Redis no esté disponible.

## 4. Sesiones

El login firma un JWT y crea `sesion:{token}` (hash con `userId`, `nombre`, `rol`) con TTL
de 30 minutos. Cada petición autenticada exige **las dos cosas**: JWT válido y sesión
existente en Redis. Así el logout es inmediato (se borra la clave) aunque el JWT no haya
vencido, y el token funciona en ambas instancias de la API.

## 5. Límite de solicitudes

Middleware con un script Lua: `INCR` del contador y `EXPIRE` en la primera solicitud de la
ventana. Al superar `RATE_LIMIT_REQUESTS` (100) en `RATE_LIMIT_WINDOW_SECONDS` (60) para la
misma IP y ruta, responde **`429 Too Many Requests`** con `Retry-After`. Si Redis no responde,
el middleware deja pasar la petición (degradación controlada).

## 6. Caché de eventos y reportes

**Patrón cache-aside** (`cached_json` en `report_service.py`):

1. Se busca la clave en Redis. Si está → respuesta con cabecera `X-Cache: hit`.
2. Si no → se ejecuta la consulta o agregación en MongoDB, se guarda con `SET ... EX 300` y se
   responde con `X-Cache: miss`.

La clave incluye los filtros (`report:sales:desde=2027-01-01&eventoId=evt_rock_01`), así que
cada combinación se guarda aparte.

**Invalidación:** `invalidate()` borra **todas** las claves `report:*` y `event:*` cuando cambia
algo que las afecta:

| Operación | Invalida |
|---|---|
| Crear, cancelar o expirar una reserva | sí |
| Pagar una orden | sí |
| Aprobar una devolución | sí |
| Crear un lote | sí |
| Crear, editar, publicar o cancelar un evento, agregar funciones | sí |

Se invalida todo en lugar de clave por clave porque una sola venta cambia varios reportes a
la vez (ocupación, inventario, ventas, ingresos...). El TTL de 5 minutos limita cuánto
tiempo podría verse un dato desactualizado si alguna invalidación fallara.

**Por qué ayuda:** los reportes recorren varias colecciones con `$lookup`; con la caché, las
consultas repetidas del panel no vuelven a ejecutar la agregación.

## 7. Cómo inspeccionarlo durante una demo

```bash
docker compose exec redis redis-cli
> KEYS lock:silla:*                 # sillas bloqueadas ahora
> TTL lock:silla:fn_rock_01:NORTE-1-12
> GET cupo:fn_rock_01:ORIENTAL      # cupo restante
> KEYS report:*                     # reportes en caché
> KEYS sesion:*                     # sesiones activas
```

> `KEYS` recorre todas las claves; sirve para la demo, pero en producción se usaría `SCAN`
> (que es lo que usa `invalidate()`).
