# Seguridad

## 1. Autenticación

| Mecanismo | Detalle | Código |
|---|---|---|
| Contraseñas | Hash **bcrypt** (`passlib`); nunca se guardan ni se devuelven en claro (`contrasenaHash` se elimina de las respuestas) | `app/core/security.py` |
| Token | **JWT HS256** firmado con `JWT_SECRET`; incluye `sub` (usuario), `rol` y vencimiento (`JWT_EXPIRE_MINUTES`, 60 min) | `app/core/security.py` |
| Sesión | Hash Redis `sesion:{token}` con TTL de 30 min (`SESSION_TTL_SECONDS`) | `app/services/auth_service.py` |
| Verificación | Cada petición protegida exige un JWT válido **y** que su sesión exista en Redis | `app/api/dependencies.py` |
| Logout | Borra la sesión: el token deja de servir de inmediato, aunque el JWT no haya vencido | `auth_service.logout` |

Los errores de autenticación responden `401` con un mensaje concreto: token no
proporcionado, token inválido o expirado, sesión expirada o cerrada, usuario no encontrado.

## 2. Autorización por roles (RBAC)

`require_role(...)` se aplica como dependencia en cada ruta y responde `403` si el rol no
corresponde.

| Rol | Puede |
|---|---|
| `comprador` | Ver eventos y disponibilidad, reservar, pagar, ver sus boletas, órdenes y reservas, solicitar devoluciones de sus boletas |
| `validador` | Validar boletas en puerta |
| `organizador` | Gestionar sus eventos, lotes y facturas; aprobar o rechazar devoluciones de sus eventos; ver reportes y las reservas de sus funciones |
| `administrador` | Todo lo anterior, además de recintos, organizadores y validación |

Además de los roles, los servicios comprueban **la propiedad de los datos**: un comprador
solo ve o cancela sus reservas, órdenes y boletas (`403` si no son suyas), y un organizador
solo ve lo que pertenece a su `organizadorId`.

## 3. Integridad de las boletas

- **Código firmado:** `codigo = {boletaId}.{HMAC-SHA256(boletaId, TICKET_HMAC_SECRET)}`. Sin el
  secreto no se puede fabricar un código válido. La firma se compara con
  `hmac.compare_digest` (tiempo constante).
- **QR:** contiene el código firmado; se genera al emitir la boleta.
- **Un solo ingreso:** el cambio `valida → usada` es una actualización condicionada al estado,
  y `lock:validacion:{boletaId}` (5 s) evita que dos puertas la acepten a la vez.
- **Auditoría:** todo intento (aceptado o no) se guarda en `validaciones` con resultado,
  puerta, validador y fecha. El reporte R-12 agrupa los intentos sospechosos.

## 4. Protección contra abuso y errores de consistencia

| Riesgo | Defensa |
|---|---|
| Doble venta de una silla | Bloqueo Redis `SET NX` + índice único parcial en `boletas` |
| Sobreventa de zonas generales | Script Lua atómico sobre `cupo:*` |
| Doble cobro | Clave de idempotencia (Redis `idem:*` + índice único en `ordenes`) |
| Exceso de solicitudes | Límite por IP y ruta: 100 por minuto → `429` con `Retry-After` |
| Datos de entrada inválidos | Validación Pydantic en todos los cuerpos (`422` con el detalle) |
| Inyección NoSQL | Los filtros se construyen en el servidor con valores tipados por Pydantic; no se aceptan operadores `$` desde el cliente |

## 5. Secretos y configuración

- Los secretos (`JWT_SECRET`, `TICKET_HMAC_SECRET`) se leen de variables de entorno (`.env`).
- `.env` está en `.gitignore`; solo se versiona `.env.example`, con valores de ejemplo.
- **Antes de cualquier despliegue real** hay que reemplazar esos valores por cadenas largas y
  aleatorias, por ejemplo: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

## 6. Limitaciones conocidas

Son decisiones aceptables para un entorno académico local, pero conviene conocerlas:

| # | Limitación | Riesgo | Corrección sugerida |
|---|---|---|---|
| 1 | `POST /auth/register` acepta cualquier `rol`, incluido `administrador`. El frontend solo ofrece *Comprador* y *Validador*, pero la API lo permite desde Swagger o curl. | **Alto:** cualquiera puede obtener permisos de administrador. | Forzar `comprador` en el registro público y crear los demás roles solo con un administrador autenticado. |
| 2 | La cuenta de *Validador* también se puede autorregistrar. | Medio: cualquiera puede validar boletas. | Igual que el punto 1. |
| 3 | `restriccionEdad` del evento se guarda pero no se aplica al reservar ni al pagar. | Regla de negocio no aplicada. | Comparar la edad del comprador con la restricción en `create_reservation` y responder `403`. |
| 4 | CORS permite cualquier origen (`allow_origins=["*"]`). | Bajo en local. | Limitar a la URL del frontend en producción. |
| 5 | Sin HTTPS: los servicios se exponen por HTTP en `localhost`. | El token viaja en claro fuera de `localhost`. | Poner un proxy con TLS delante de la API. |
| 6 | El token se guarda en `localStorage` del navegador. | Un XSS podría leerlo. | Cookie `HttpOnly` + `SameSite`. |
| 7 | El límite de solicitudes es por IP: detrás de un proxy todos comparten IP. | Bloqueos injustos o límite eludible. | Usar la IP real (`X-Forwarded-For` de confianza) o limitar por usuario. |
| 8 | MongoDB y Redis no tienen contraseña, PostgreSQL usa una de demostración (`ticketflow`), ninguno usa TLS y los tres publican su puerto en el equipo. | Bajo en local; inaceptable en un servidor. | Credenciales fuertes, red interna sin puertos publicados y TLS. |
