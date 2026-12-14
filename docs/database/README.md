# Base de datos: MongoDB

## 1. Decisiones NoSQL

### Por qué MongoDB

| Necesidad del dominio | Cómo la resuelve MongoDB |
|---|---|
| Recintos con geometrías distintas (teatro con filas, estadio con tribunas y zonas generales, sala con mesas) | Un mismo documento `recintos` admite secciones `numerada`, `mesa` o `general`, cada una con su propia estructura. Registrar un recinto nuevo no cambia el esquema ni el código. |
| Atributos de evento que varían por categoría (artistas, duración, género, equipos...) | Campo `atributos` libre dentro del evento. |
| Leer un evento con todas sus funciones y precios para mostrar la cartelera | Funciones y precios embebidos: **una lectura**, sin `JOIN`. |
| Reportes con agrupaciones, rangos y cruces | Pipeline de agregación (`$lookup`, `$unwind`, `$group`, `$bucket`, `$facet`). |
| Impedir la doble venta de una silla | Índice único **parcial** sobre las boletas vigentes, más actualizaciones atómicas condicionadas al estado. |

### Embebido vs. referencia

Regla usada: **se embebe lo que se lee siempre junto y crece poco; se referencia lo que crece
sin límite o tiene ciclo de vida propio.**

| Relación | Decisión | Motivo |
|---|---|---|
| Recinto → secciones → filas/mesas | **Embebido** | Se leen siempre juntos para dibujar el mapa; un recinto tiene pocas secciones. |
| Evento → funciones → precios | **Embebido** | La cartelera muestra el evento con sus fechas y precios; pocas funciones por evento. |
| Reserva / orden → ítems | **Embebido** | Los ítems no existen fuera de su reserva u orden. |
| Evento → organizador, función → recinto | **Referencia** (`organizadorId`, `recintoId`) | Se comparten entre muchos eventos y cambian de forma independiente. |
| Silla vendida → boleta | **Documento propio** (`boletas`) | Crece con cada venta, tiene estados (`valida`, `usada`, `devuelta`) y es la unidad de la restricción única. Las sillas **no** se guardan como documentos dentro del recinto: su estado se deduce de boletas, reservas y bloqueos Redis. |
| Intentos de validación | **Documento propio** (`validaciones`) | Crecen sin límite y son de auditoría. |
| Datos copiados en la orden (`categoria`, `organizadorId`, `edadComprador`) | **Desnormalizado** | Los reportes R-06, R-07 y R-09 agrupan por ellos sin `$lookup`, y conservan el valor al momento de la compra. |

### Consistencia sin transacciones multi-documento

- **Cambios de estado atómicos:** `find_one_and_update` con el estado esperado en el filtro
  (`{_id, estado: "activa"}` → `pagada`; `{_id, estado: "valida"}` → `usada`). Si otra
  operación cambió el estado antes, la actualización no encuentra el documento y se responde 409.
- **Índices únicos como última barrera:** aunque Redis fallara, MongoDB rechaza una segunda
  boleta vigente para la misma silla y una segunda orden con la misma clave de idempotencia.
- **Redis como barrera rápida y distribuida** (ver [Redis](../redis/README.md)); MongoDB conserva
  el estado definitivo.

## 2. Colecciones

| Colección | Contenido | Escribe |
|---|---|---|
| `usuarios` | Cuentas, hash de contraseña, fecha de nacimiento, rol | `auth_service` |
| `organizadores` | Razón social, NIT, comisión, política de devoluciones | `organizer_service` |
| `recintos` | Secciones embebidas (filas, mesas o aforo) y `capacidad_total` | `venue_service`, `batch_service` |
| `eventos` | Datos del evento, `atributos` libres y funciones embebidas con precios | `event_service`, `batch_service` |
| `reservas` | Reservas temporales con ítems y vencimiento | `reservation_service` |
| `ordenes` | Pago de una reserva, con ítems, subtotal y datos desnormalizados | `order_service` |
| `boletas` | Una boleta por persona, con código firmado y QR | `ticket_service` |
| `validaciones` | Cada intento de ingreso, aceptado o rechazado | `ticket_service` |
| `devoluciones` | Solicitudes de reembolso o cambio de función | `refund_service` |
| `lotes` / `facturas` | Ampliaciones de cupo y su factura con comisión | `batch_service` |

### Documentos de ejemplo

**`recintos`**: modelo genérico del espacio físico (extracto: se omiten dos filas y la sección `OCCIDENTAL`).
```json
{
  "_id": "rec_estadio_01",
  "nombre": "Estadio Pascual Guerrero",
  "tipo": "estadio",
  "ciudad": "Cali",
  "capacidad_total": 8150,
  "secciones": [
    { "codigo": "NORTE", "tipo": "numerada", "filas": [{ "fila": "1", "sillas": 50 }] },
    { "codigo": "ORIENTAL", "tipo": "general", "capacidad": 5000 }
  ]
}
```

| Tipo de sección | Estructura | Identificador de la unidad vendible |
|---|---|---|
| `numerada` | `filas: [{fila, sillas}]` | `SECCION-FILA-NUMERO`, p. ej. `NORTE-1-12` |
| `mesa` | `mesas: [{mesa, capacidad}]` | `SECCION-MESA`, p. ej. `PRINCIPAL-M1` |
| `general` | `capacidad` | Sin identificador: se vende por cupo (`cantidad`) |

**`eventos`**: funciones y precios embebidos.
```json
{
  "_id": "evt_rock_01",
  "nombre": "Concierto Rock Nacional",
  "categoria": "musica",
  "organizadorId": "org_prod_01",
  "estado": "publicado",
  "restriccionEdad": 16,
  "atributos": { "artistas": ["Banda X", "Grupo Y"], "genero": "rock" },
  "funciones": [{
    "funcionId": "fn_rock_01",
    "fechaHora": "2027-02-14T19:00:00-05:00",
    "recintoId": "rec_estadio_01",
    "ciudad": "Cali",
    "estado": "abierta",
    "precios": { "NORTE": 250000, "ORIENTAL": 80000 }
  }]
}
```

**`reservas`**
```json
{
  "_id": "res_7f31a2c0",
  "funcionId": "fn_rock_01",
  "usuarioId": "usr_1a2b3c4d",
  "items": [
    { "seccion": "NORTE", "silla": "NORTE-1-12", "cantidad": 1 },
    { "seccion": "ORIENTAL", "silla": null, "cantidad": 2 }
  ],
  "estado": "activa",
  "creadaEn": "2026-12-14T10:00:00+00:00",
  "expiraEn": "2026-12-14T10:10:00+00:00"
}
```
Estados: `activa` → `pagada` | `cancelada` | `expirada`.

**`ordenes`**
```json
{
  "_id": "ord_5e1c...",
  "idempotencyKey": "front-6f0d...",
  "reservaId": "res_7f31a2c0",
  "compradorId": "usr_1a2b3c4d",
  "funcionId": "fn_rock_01",
  "organizadorId": "org_prod_01",
  "categoria": "musica",
  "edadComprador": 26,
  "items": [{ "seccion": "NORTE", "silla": "NORTE-1-12", "cantidad": 1, "precioUnitario": 250000, "subtotal": 250000 }],
  "subtotal": 250000,
  "estado": "pagada",
  "metodoPago": "simulado",
  "fechaCreacion": "2026-12-14T10:03:00+00:00"
}
```

**`boletas`**
```json
{
  "_id": "bol_3cd8cd5b4359",
  "codigo": "bol_3cd8cd5b4359.d169f675...",
  "firma": "d169f675...",
  "qr": "data:image/png;base64,iVBORw0...",
  "ordenId": "ord_5e1c...",
  "compradorId": "usr_1a2b3c4d",
  "funcionId": "fn_rock_01",
  "seccion": "NORTE",
  "silla": "NORTE-1-12",
  "cantidad": 1,
  "precio": 250000,
  "estado": "valida",
  "emitidaEn": "2026-12-14T10:03:00+00:00",
  "usadaEn": null
}
```
Estados: `valida` → `usada` | `devuelta` (| `anulada`).

**`validaciones`**
```json
{ "_id": "val_3ff0...", "boletaId": "bol_3cd8cd5b4359", "codigoPresentado": "bol_3cd8...",
  "resultado": "ya_usada", "puerta": "PUERTA-1", "validadorId": "usr_admin_01",
  "fecha": "2027-02-14T18:40:00+00:00" }
```
`resultado`: `aceptada`, `ya_usada`, `boleta_devuelta`, `boleta_anulada`, `firma_invalida`,
`validacion_concurrente`, `boleta_no_encontrada`.

**`devoluciones`**: `ordenId`, `boletaId`, `compradorId`, `tipo` (`reembolso` | `cambio_funcion`),
`motivo`, `nuevaFuncionId`, `monto`, `estado` (`pendiente` → `aprobada` | `rechazada`),
`solicitadaEn`, `procesadaEn`, `procesadaPor`, `motivoRechazo`.

**`lotes`** y **`facturas`**: un lote registra `tipo` (`preventa`, `ampliacion`, `nueva_seccion`,
`nueva_funcion`), `cantidad` y `precio`; su factura guarda `subtotal`, `comisionPorcentaje`,
`comision` y `totalOrganizador`.

## 3. Índices

Se crean al arrancar la API (`create_indexes()` en `backend/app/core/database.py`). El seed
reutiliza la misma función, así que existe **una sola definición**.

| Colección | Índice | Tipo | Para qué |
|---|---|---|---|
| `usuarios` | `correo` | único | Un correo por cuenta; búsqueda en el login. |
| `eventos` | `estado, categoria, funciones.fechaHora` | compuesto | Cartelera pública filtrada por estado, categoría y fecha. |
| `ordenes` | `idempotencyKey` | **único parcial** (`$exists`) | Un reintento de pago nunca crea una segunda orden. |
| `ordenes` | `compradorId, fechaCreacion ↓` | compuesto | Historial de compras de un usuario. |
| `ordenes` | `funcionId, estado` | compuesto | Ventas de una función (reportes). |
| `boletas` | `funcionId, silla` | **único parcial** (`estado ∈ {valida, usada}` y `silla` de tipo texto) | **Última barrera contra la doble venta.** Es parcial para que una boleta devuelta libere la silla y para no aplicar a las zonas generales, que no tienen silla. |
| `boletas` | `codigo` | único | Búsqueda de la boleta en la validación. |
| `validaciones` | `boletaId, fecha ↓` | compuesto | Historial de intentos de una boleta. |
| `reservas` | `funcionId, estado, expiraEn` | compuesto | Reservas activas de una función y búsqueda de vencidas por el trabajador de expiración. |
| `reservas` | `usuarioId, creadaEn ↓` | compuesto | Pestaña *Reservas* del usuario. |
| `lotes` | `funcionId, estado, creadoEn ↓` y `organizadorId, creadoEn ↓` | compuestos | Lotes por función y por organizador. |
| `facturas` | `loteId` | único | Una factura por lote. |
| `facturas` | `organizadorId, fechaEmision ↓` | compuesto | Facturas de un organizador. |
| `devoluciones` | `compradorId, solicitadaEn ↓` y `boletaId, estado` | compuestos | Solicitudes de un comprador; detectar una solicitud pendiente de la misma boleta. |

## 4. Agregaciones de los reportes

Todos los reportes son pipelines de `aggregate()` (`backend/app/services/report_service.py`) y
su resultado se guarda en Redis 5 minutos.

| Reporte | Colección base | Etapas principales |
|---|---|---|
| R-01 Ocupación por función y sección | `eventos` | `$unwind` funciones → `$lookup` recintos → `$unwind` secciones → `$lookup` boletas y reservas (con `pipeline`) → `$reduce`/`$range` para las sillas → `$setIntersection` |
| R-02 Valor del inventario | `eventos` | Igual que R-01 + `$objectToArray` para el precio → precio × disponibles |
| R-03 Boletas por rango de fechas | `ordenes` | `$match` por fecha → `$lookup` eventos (filtro por evento) → `$unwind` ítems → `$group` por día |
| R-04 Organizadores y eventos | `organizadores` | `$lookup` eventos → `$map` |
| R-05 Disponibilidad por función | `eventos` | Pipeline de R-01 → `$group` por función con `$push` de secciones |
| R-06 Compradores por edad | `ordenes` | `$group` por comprador → `$bucket` (0, 18, 26, 36, 51) |
| R-07 Ventas por tipo de evento | `ordenes` | `$unwind` ítems → dos `$group` (categoría + edad) |
| R-08 Sillas más vendidas | `boletas` | `$match` vigentes con silla → `$group` → `$sort` → `$limit` |
| R-09 Ingresos por organizador | `ordenes` | `$lookup` devoluciones → `$filter` aprobadas → `$group` → `$lookup` organizadores |
| R-10 Eventos próximos con baja venta | `eventos` | `$convert` de fechas → ventana de días → pipeline de R-01 → `$match` ocupación < 30 % |
| R-11 Devoluciones | `devoluciones` | `$group` por estado |
| R-12 Intentos de fraude | `validaciones` | `$match` rechazos → `$lookup` boletas → `$lookup` eventos (con `pipeline`) → `$group` |
| R-13 Asistencia | `boletas` | `$lookup` validaciones aceptadas → `$facet` (por función / por puerta y franja) |

## 5. Datos de ejemplo

`scripts/seed.py` borra y vuelve a crear recintos, organizadores, eventos y el administrador.
No borra reservas, órdenes ni boletas; para empezar de cero usa `docker compose down -v`.

| Dato | Contenido |
|---|---|
| Recintos | Teatro Municipal (Platea, Balcón numeradas + General), Estadio Pascual Guerrero (Norte numerada + Oriental y Occidental generales), Sala La Quinta Bar (mesas + VIP numerada) |
| Organizadores | Productora Eventos (`hasta_48h_antes`), Colombia Comedy Club (`sin_devolucion`) |
| Eventos | Concierto Rock Nacional (`fn_rock_01`, `fn_rock_02`), Noche de Comedia (`fn_comedy_01`) |

## 6. Restricción de silla única: cómo se prueba

```bash
docker compose exec mongodb mongosh ticketflow --eval 'db.boletas.getIndexes()'
```
Una segunda boleta `valida` con el mismo `funcionId` y `silla` produce `E11000 duplicate key`.

## 7. Modelo relacional equivalente (PostgreSQL)

Para la comparación de rendimiento, `scripts/postgres/schema.sql` define el mismo dominio
normalizado (15 tablas) y `scripts/sync_postgres.py` copia los datos de MongoDB.

| MongoDB (embebido) | PostgreSQL (normalizado) |
|---|---|
| `recintos.secciones[]` | `secciones` |
| `filas` / `mesas` | `ubicaciones` (una fila por silla o mesa) |
| `eventos.funciones[]`, `precios{}` | `funciones`, `precios_funcion` |
| `items[]` de reservas y órdenes | `reserva_items`, `orden_items` |
| `atributos` libres | columna `JSONB` |
| índice único parcial de boletas | `CREATE UNIQUE INDEX ... WHERE estado IN ('valida','usada') AND silla IS NOT NULL` |

```bash
docker compose exec api python scripts/sync_postgres.py
docker compose exec postgres psql -U ticketflow -d ticketflow_compare -c "\dt"
```

Consulta equivalente al reporte R-09 en SQL (da el mismo resultado que la agregación):
```sql
SELECT o.organizador_id,
       sum(o.subtotal)                        AS ventas_brutas,
       coalesce(sum(d.monto), 0)              AS reembolsos,
       sum(o.subtotal) - coalesce(sum(d.monto), 0) AS ingreso_neto
FROM ordenes o
LEFT JOIN (SELECT orden_id, sum(monto) AS monto
           FROM devoluciones WHERE estado = 'aprobada' GROUP BY orden_id) d
       ON d.orden_id = o.id
WHERE o.estado IN ('pagada', 'reembolsada')
GROUP BY o.organizador_id;
```

> La medición comparativa (tiempos, solicitudes por segundo, errores; con y sin Redis, y
> frente a PostgreSQL) está planeada con k6 y aún no forma parte de este repositorio.
