# Arquitectura

TicketFlow sigue una **arquitectura por capas**: cada capa solo conoce a la de abajo.
Las rutas no hablan con MongoDB y los repositorios no conocen HTTP.

## 1. Vista general de despliegue

```mermaid
flowchart LR
    U[Navegador] -->|HTTP :5173| FE[frontend<br/>React + Vite]
    FE -->|REST JSON :8000| API1[api<br/>FastAPI]
    K6[k6 / scripts de carga] -->|:8000| API1
    K6 -->|:8001| API2[api-2<br/>FastAPI]
    API1 --> M[(MongoDB 7)]
    API2 --> M
    API1 --> R[(Redis 7)]
    API2 --> R
    S[scripts/sync_postgres.py] --> M
    S --> P[(PostgreSQL 16<br/>comparación)]
```

- Las dos instancias de API son **idénticas y sin estado propio**: todo el estado compartido
  vive en MongoDB (persistente) y Redis (bloqueos, sesiones, caché). Por eso una silla
  bloqueada desde `:8000` aparece bloqueada en `:8001` y un token sirve en ambas.
- Docker Compose define *healthchecks* para MongoDB, Redis, PostgreSQL y las APIs; las APIs
  esperan a que MongoDB y Redis estén sanos y el frontend espera a la API.
- PostgreSQL no participa en la operación: recibe una copia de los datos para comparar
  ambos modelos (ver [Base de datos](../database/README.md#7-modelo-relacional-equivalente-postgresql)).

## 2. Capas del backend

```mermaid
flowchart TB
    subgraph HTTP
        MW[Middleware<br/>CORS · límite de solicitudes Redis]
        RT[Rutas — app/api/routes<br/>validación Pydantic · OpenAPI]
        DP[Dependencias — app/api/dependencies.py<br/>sesión JWT+Redis · roles · conexiones]
    end
    subgraph Dominio
        SV[Servicios — app/services<br/>reglas de negocio · bloqueos · caché]
    end
    subgraph Datos
        RP[Repositorios — app/repositories<br/>consultas MongoDB]
        CO[Core — app/core<br/>config · conexiones · índices · seguridad]
    end
    MW --> RT --> DP --> SV
    SV --> RP --> MDB[(MongoDB)]
    SV --> RDS[(Redis)]
    CO -.-> SV
    CO -.-> RP
```

| Capa | Carpeta | Responsabilidad | No debe |
|---|---|---|---|
| Middleware | `app/main.py` | CORS y límite de solicitudes por IP y ruta (`ratelimit:*` en Redis) | Conocer reglas de negocio |
| Rutas | `app/api/routes/` | Recibir la petición, validar el cuerpo con Pydantic, declarar la documentación OpenAPI y delegar | Consultar MongoDB directamente |
| Dependencias | `app/api/dependencies.py` | Resolver la sesión (JWT + `sesion:*` en Redis), exigir roles, entregar conexiones | Contener lógica de dominio |
| Esquemas | `app/schemas/` | Contratos de entrada (validación) y de salida (documentación) | — |
| Servicios | `app/services/` | Reglas de negocio: disponibilidad, bloqueos, pagos idempotentes, firmas, devoluciones, reportes, caché | Conocer HTTP más allá de `HTTPException` |
| Repositorios | `app/repositories/` | Operaciones CRUD sobre una colección | Aplicar reglas de negocio |
| Core | `app/core/` | Configuración (`config.py`), conexiones e índices (`database.py`), hash y JWT (`security.py`) | — |

> Algunos servicios con lógica intensiva de concurrencia (reservas, boletas, reportes) usan
> `db.<colección>` directamente para operaciones atómicas como `find_one_and_update`
> condicionado al estado y para pipelines de agregación.

### Módulos de dominio

| Módulo | Ruta | Servicio | Colecciones | Claves Redis |
|---|---|---|---|---|
| Autenticación | `auth.py` | `auth_service` | `usuarios` | `sesion:*` |
| Recintos | `venues.py` | `venue_service` | `recintos` | — |
| Organizadores | `organizers.py` | `organizer_service` | `organizadores` | — |
| Eventos | `events.py` | `event_service` | `eventos` | `event:*` |
| Disponibilidad y reservas | `availability.py`, `reservations.py` | `reservation_service` | `reservas`, `boletas` | `lock:silla:*`, `cupo:*`, `reserva:*` |
| Órdenes | `orders.py` | `order_service` | `ordenes` | `idem:*` |
| Boletas | `tickets.py` | `ticket_service` | `boletas`, `validaciones` | `lock:validacion:*` |
| Devoluciones | `refunds.py` | `refund_service` | `devoluciones` | libera `lock:silla:*` / `cupo:*` |
| Lotes y facturas | `batches.py` | `batch_service` | `lotes`, `facturas` | `cupo:*` |
| Reportes | `reports.py` | `report_service` | todas (agregaciones) | `report:*` |

### Procesos en segundo plano

Al arrancar (`lifespan` en `app/core/database.py`) la API conecta MongoDB y Redis, crea los
índices y lanza un **trabajador de expiración** que cada 5 segundos marca como `expirada`
toda reserva activa vencida y libera sus sillas y cupos.

## 3. Frontend

| Pieza | Archivo | Función |
|---|---|---|
| Aplicación y pestañas | `src/App.jsx` | Eventos (mapa + carrito), Mis boletas, Reservas, Ventas, Reportes, Administración |
| Mapa de sillas | `src/components/SeatMap/` | SVG con forma de estadio, zoom, arrastre, 2D/3D, tooltip y estados |
| Estados de reserva | `src/components/ReservationsPanel.jsx` | Filtros por estado, cuenta regresiva, retomar o cancelar |
| Administración | `src/components/AdminPanel.jsx` | Recintos, organizadores, eventos, lotes, devoluciones y validación en puerta |
| Cliente HTTP | `src/services/api.js` | Llamadas REST con el token Bearer de `localStorage` |
| Utilidades | `src/utils/` | Carrito, reservas, etiquetas de reportes (con pruebas Vitest) |

## 4. Flujos principales

### 4.1 Compra: reservar y pagar

```mermaid
sequenceDiagram
    actor C as Comprador
    participant FE as Frontend
    participant API as API (cualquier instancia)
    participant R as Redis
    participant M as MongoDB
    C->>FE: elige sillas en el mapa
    FE->>API: GET /shows/{id}/availability
    API->>M: boletas vendidas + reservas activas
    API->>R: lock:silla:* y cupo:*
    API-->>FE: estado de cada silla
    C->>FE: Reservar
    FE->>API: POST /reservations
    API->>R: SET lock:silla:{fn}:{silla} NX EX 600
    alt silla ya bloqueada
        API-->>FE: 409 La silla no está disponible
    else bloqueo obtenido
        API->>R: script Lua: descuenta cupo general
        API->>M: insert reserva (activa, expira en 10 min)
        API->>R: invalida report:* y event:*
        API-->>FE: 201 reserva + expiraEn (inicia temporizador)
    end
    C->>FE: Confirmar pago
    FE->>API: POST /orders {reservaId, idempotencyKey}
    API->>R: SET idem:{clave} NX (pago en curso)
    API->>M: reserva activa→pagada (condicional) · insert orden
    API->>M: insert boletas (índice único funcionId+silla)
    API->>R: borra lock:silla:* · invalida caché
    API-->>FE: 201 orden (repetir la misma clave → 200 misma orden)
```

### 4.2 Validación en puerta

```mermaid
sequenceDiagram
    actor V as Validador
    participant API
    participant R as Redis
    participant M as MongoDB
    V->>API: POST /tickets/validate {codigo, puerta}
    API->>M: busca la boleta del código
    alt no existe
        API->>M: registra intento boleta_no_encontrada
        API-->>V: 404
    else firma HMAC no coincide
        API->>M: registra intento firma_invalida
        API-->>V: 422
    else
        API->>R: SET lock:validacion:{boleta} NX EX 5
        alt otro validador la tiene
            API->>M: registra validacion_concurrente
            API-->>V: 409
        else
            API->>M: valida→usada (condicional al estado)
            API->>M: registra intento aceptada
            API-->>V: 200 aceptada
        end
    end
```

Todos los intentos quedan en `validaciones`, que alimenta los reportes R-12 (fraude) y R-13 (asistencia).

### 4.3 Devolución

1. El comprador (o un administrador) solicita `reembolso` o `cambio_funcion` de una boleta `valida`.
   Se valida la política del organizador (`sin_devolucion` o `hasta_48h_antes`).
2. El organizador del evento o un administrador **aprueba**: la boleta pasa a `devuelta`,
   se libera su silla (`lock:silla:*`) o su cupo (`cupo:*`), la orden pasa a `reembolsada`
   y se invalida la caché de reportes. En un cambio de función se registran
   `funcionOrigenId` y `funcionDestinoId`.
3. O **rechaza** con un motivo: la boleta sigue válida.

### 4.4 Reportes con caché

```mermaid
flowchart LR
    Q[GET /reports/x] --> C{¿report:x:filtros<br/>en Redis?}
    C -- sí --> H[responde · X-Cache: hit]
    C -- no --> A[pipeline aggregate<br/>en MongoDB] --> S[SET con TTL 300 s] --> MS[responde · X-Cache: miss]
    V[venta · reserva · devolución · cambio de evento] --> I[borra report:* y event:*]
```
