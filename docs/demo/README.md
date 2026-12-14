# Guía de demostración

Guion de unos **20 minutos** para presentar TicketFlow. Cada paso indica qué hacer en la
interfaz, qué se debe ver y qué explicar. Los pasos marcados con ⭐ muestran lo central del
proyecto: concurrencia y Redis.

## Antes de la presentación

### Preparar el entorno (unos 10 minutos)

```bash
docker compose down -v                                 # datos limpios
docker compose up -d --build --wait
docker compose exec api python scripts/seed.py
```

- [ ] `docker compose ps` muestra los 6 servicios; las APIs, MongoDB, Redis y PostgreSQL *healthy*.
- [ ] http://localhost:5173 carga la cartelera con *Concierto Rock Nacional* y *Noche de Comedia*.
- [ ] Desde el frontend (**Mis boletas → Crear cuenta**, tipo *Comprador*), crear:
  - `ana@demo.com` / `Demo123!`, nacida en 2000.
  - `beto@demo.com` / `Demo123!`, nacido en 1985 (cae en otro rango del reporte de edades).
- [ ] **15 minutos antes:** con Ana, reservar una silla y **no pagarla**. Al empezar la demo ya
  estará *expirada* y servirá para mostrar ese estado sin esperar 10 minutos.

### Ventanas abiertas

| Ventana | Uso |
|---|---|
| Navegador normal | Ana (comprador) |
| Ventana de incógnito | Beto (comprador) y después admin; cada ventana guarda su propia sesión |
| Pestaña | http://localhost:8000/docs |
| Pestaña | http://localhost:8001/docs |
| Terminal | Comandos de Docker y `redis-cli` |

Administrador: `admin@ticketflow.com` / `Admin123!`.

---

## Guion

### 1. Arquitectura (2 min)

**Hacer:** `docker compose ps`.

**Explicar:**
- Hay seis servicios: dos instancias idénticas de la API, MongoDB, Redis, PostgreSQL y el frontend.
- Las APIs no guardan estado propio: lo compartido está en MongoDB (persistente) y Redis
  (bloqueos, sesiones y caché). Eso es lo que permite tener dos instancias.
- El código está organizado por capas: rutas → servicios → repositorios
  ([Arquitectura](../architecture/README.md)).

### 2. Modelo genérico de recintos (2 min)

**Hacer:** como admin, **Administración → 1. Recintos**.

**Se ve:** teatro (sillas numeradas por fila), estadio (tribuna numerada y zonas generales) y
sala de comedia (mesas).

**Explicar:** un solo tipo de documento con secciones `numerada`, `mesa` o `general` describe
cualquier recinto. Las sillas no son documentos: su estado se deduce de boletas, reservas y
bloqueos Redis ([Base de datos](../database/README.md#embebido-vs-referencia)).

Opcional: `docker compose exec mongodb mongosh ticketflow --eval 'db.recintos.findOne({_id:"rec_estadio_01"})'`.

### 3. Mapa interactivo (2 min)

**Hacer:** pestaña **Eventos** → *Concierto Rock Nacional* → función del **14 de febrero** (Estadio Pascual Guerrero, `fn_rock_01`).

**Mostrar:** zoom con la rueda, arrastre, botón **Perspectiva 3D**, tooltip con fila, silla y
precio, y la leyenda de estados. Hacer clic en una zona general (*Oriental*) suma cupos.

### 4. Carrito con temporizador ⭐ (3 min)

**Hacer:** como **Ana**, elegir 2 sillas de *NORTE* y 2 cupos de *ORIENTAL* → **Reservar**.

**Se ve:** temporizador de 10:00 bajando, carrito con el detalle y el total. Recargar con
**F5**: la reserva y el temporizador se recuperan.

**Mostrar en Redis:**
```bash
docker compose exec redis redis-cli KEYS "lock:silla:*"
docker compose exec redis redis-cli TTL lock:silla:fn_rock_01:NORTE-1-1    # usar una silla reservada
docker compose exec redis redis-cli GET cupo:fn_rock_01:ORIENTAL
```

**Explicar:** `SET lock:silla:... NX EX 600` toma la silla solo si nadie la tiene, y la
libera sola a los 10 minutos. El cupo general se descuenta con un script Lua atómico
([Redis](../redis/README.md)).

### 5. No hay doble venta ⭐ (2 min)

**Hacer:** en incógnito, como **Beto**, abrir la misma función y pulsar **Actualizar** en el mapa.

**Se ve:** las sillas de Ana aparecen reservadas y no se pueden elegir.

**Explicar:** aunque dos personas pidan la misma silla en el mismo milisegundo, y por
instancias distintas de la API, solo una obtiene el bloqueo; la otra recibe `409`. Se probó
con 20 solicitudes simultáneas entre `:8000` y `:8001`: 1 éxito y 19 rechazos. Además, el
índice único parcial de `boletas` en MongoDB impide una segunda boleta para la misma silla.

Opcional, si k6 está instalado: `k6 run tests/performance/reservation.js` y mostrar
`reservations_created ≤ 1` ([Pruebas](../testing/README.md#4-concurrencia-con-k6)).

### 6. Pago idempotente y Mis boletas con QR (2 min)

**Hacer:** como **Ana**, **Confirmar pago simulado** → pestaña **Mis boletas**.

**Se ve:** una boleta por persona (2 sillas + 2 cupos = 4 boletas), cada una con QR, evento,
fecha, recinto, sección, silla y estado `valida`.

**Explicar:** el pago lleva una `idempotencyKey`; repetirlo devuelve la misma orden (`200`) en
vez de crear otra. El código del QR va firmado con HMAC-SHA256.

### 7. Estados de reserva (1 min)

**Hacer:** como Ana, pestaña **Reservas**.

**Se ve:** filtros *Activa, Pagada, Cancelada, Expirada* con su conteo: la pagada y la que se
dejó expirar antes de la demo.

Como admin, **Reservas → Todas**: las de todos los usuarios.

### 8. Validación en puerta y antifraude (2 min)

**Hacer:** como admin, **Administración → 6. Acceso en puertas**.

1. Elegir una boleta de Ana → **Validar ahora** → **aceptada**.
2. La misma boleta otra vez → **rechazada: ya usada**.
3. Pegar el código `bol_123.falso` → **rechazada**.

**Explicar:** el paso `valida → usada` es atómico y condicionado al estado; cada intento queda
en `validaciones` para auditoría y para el reporte de fraude.

### 9. Devolución (1 min)

**Hacer:** **Administración → 5. Devoluciones** → elegir otra boleta válida de Ana →
*Reembolso* → crear → **Aprobar**. Luego **Eventos → Actualizar** en el mapa.

**Se ve:** la silla devuelta vuelve a estar libre.

### 10. Reportes y caché ⭐ (3 min)

**Hacer:** como admin, pestaña **Reportes** → **Ocupación** dos veces seguidas.

**Se ve:** la primera vez *"Datos consultados en MongoDB"*; la segunda, *"Datos actualizados desde caché"*.

Después, una compra con Beto y abrir el reporte otra vez: vuelve a *MongoDB*, porque la venta
invalidó la caché.

**Reportes para mostrar con los datos de la demo:**

| Reporte | Qué se ve |
|---|---|
| Compradores por edad (R-06) | Ana y Beto en rangos distintos |
| Intentos de fraude (R-12) | Los intentos rechazados del paso 8 |
| Asistencia (R-13) | La boleta validada, por función y por puerta |
| Devoluciones (R-11) e Ingresos (R-09) | El reembolso del paso 9 descontado |
| Eventos con bajas ventas (R-10) | Poner **Próximos días = 90**: las funciones son del 23 de enero y del 14 y 15 de febrero de 2027 |

**Explicar:** los 13 reportes son pipelines de agregación de MongoDB (`$lookup`, `$unwind`,
`$group`, `$bucket`, `$facet`) y se guardan 5 minutos en Redis.

### 11. Swagger y las dos instancias (2 min)

1. En http://localhost:8000/docs: `POST /api/v1/auth/login` con el admin; copiar `access_token`.
2. En http://localhost:8001/docs: **Authorize**, pegar el token y ejecutar `GET /api/v1/reservations`.
   Funciona porque la sesión vive en Redis y la comparten ambas instancias.
3. Abrir cualquier endpoint: descripción en español, esquema de respuesta y errores
   documentados (401, 403, 404, 409, 422, 429).
4. `GET /api/v1/events` dos veces: cabecera `x-cache: miss` y luego `hit`.

### 12. Comparación con PostgreSQL (1 min)

```bash
docker compose exec api python scripts/sync_postgres.py
docker compose exec postgres psql -U ticketflow -d ticketflow_compare -c "\dt"
```

**Explicar:** el mismo dominio en un modelo relacional. Lo que en MongoDB va embebido aquí son
tablas hijas con llaves foráneas (15 tablas frente a 10 colecciones), y el evento con sus
funciones y precios necesita `JOIN` de tres tablas.

### 13. Pruebas automáticas (1 min)

```bash
docker compose exec api python -m pytest tests/unit -q
docker compose exec frontend npx vitest run
```

Esperado: **302** pruebas de backend y **26** de frontend pasando.

---

## Preguntas probables y respuestas cortas

| Pregunta | Respuesta |
|---|---|
| ¿Qué pasa si Redis se cae? | No se puede iniciar sesión ni reservar hasta que vuelva (las sesiones y los bloqueos viven en Redis), pero no hay ventas incorrectas: el índice único de MongoDB sigue impidiendo la doble venta y las reservas persisten en MongoDB. El límite de solicitudes deja pasar las peticiones. |
| ¿Y si la API se cae con una silla bloqueada? | El bloqueo tiene TTL de 10 minutos y se libera solo; el trabajador de expiración marca la reserva como `expirada`. |
| ¿Por qué no guardar cada silla como documento? | Un estadio tendría miles de documentos que casi nunca cambian. Se guarda la geometría y se deduce el estado de lo vendido y lo reservado. |
| ¿Por qué embeber las funciones en el evento? | Se leen siempre juntas, son pocas y así la cartelera es una sola lectura. |
| ¿Cómo se invalida la caché? | Cada venta, reserva, devolución, lote o cambio de evento borra `report:*` y `event:*`; además todo vence a los 5 minutos. |
| ¿Cómo se evita falsificar una boleta? | El código lleva una firma HMAC con un secreto del servidor; sin el secreto no se puede generar una firma válida. |
| ¿Cómo se evita cobrar dos veces? | Con la clave de idempotencia: un `SET NX` en Redis y un índice único en `ordenes`. |

## Si algo falla durante la demo

| Problema | Solución |
|---|---|
| "Tu sesión expiró" | Volver a iniciar sesión (la sesión dura 30 minutos). |
| El mapa no muestra el cambio | Botón **Actualizar** del mapa. |
| Error 429 | Demasiadas solicitudes seguidas a una ruta; esperar un minuto. |
| La API no arranca | Ver [Problemas comunes](../installation/README.md#8-problemas-comunes). |
