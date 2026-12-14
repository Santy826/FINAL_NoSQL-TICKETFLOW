"""Piezas comunes de la documentación OpenAPI (Swagger).

Las rutas usan ``errors(...)`` para declarar los errores reales que pueden
devolver y ``ok(...)`` para declarar el esquema de la respuesta exitosa.
Los esquemas se declaran en ``responses=`` (solo documentación) y no como
``response_model``: así FastAPI no recorta campos que el frontend usa, como
los datos de evento y recinto que se agregan a las boletas.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Formato estándar de error de la API."""

    detail: str = Field(..., description="Mensaje legible con la causa del error.", examples=["Evento no encontrado"])


class RequestValidationErrorItem(BaseModel):
    loc: list[str | int] = Field(..., description="Ubicación del campo inválido, por ejemplo ['body', 'correo'].")
    msg: str = Field(..., description="Mensaje de validación.")
    type: str = Field(..., description="Tipo de error de validación.")


class UnprocessableResponse(BaseModel):
    """422: el cuerpo no cumple el esquema o se viola una regla de negocio."""

    detail: str | list[RequestValidationErrorItem] = Field(
        ...,
        description=(
            "Lista de errores de validación del cuerpo o de los parámetros, "
            "o un texto cuando se incumple una regla de negocio (por ejemplo, 'Silla no válida')."
        ),
    )


DEFAULT_ERROR_DESCRIPTIONS: dict[int, str] = {
    400: "Solicitud incorrecta.",
    401: "No autenticado: falta el token Bearer, es inválido o la sesión expiró.",
    403: "El rol del usuario no tiene permiso para esta operación.",
    404: "El recurso solicitado no existe.",
    409: "Conflicto con el estado actual del recurso.",
    422: "Datos inválidos: el cuerpo o los parámetros no cumplen el esquema, o se incumple una regla de negocio.",
    429: "Demasiadas solicitudes desde la misma IP a esta ruta (límite configurable con RATE_LIMIT_*).",
    503: "MongoDB o Redis no están disponibles.",
}


def errors(*codes: int, **custom: str) -> dict[int | str, dict[str, Any]]:
    """Declara errores de una ruta.

    ``errors(401, 404, e404="Evento no encontrado")`` documenta 401 con el texto
    por defecto y 404 con un texto propio.
    """
    result: dict[int | str, dict[str, Any]] = {}
    for code in codes:
        description = custom.get(f"e{code}", DEFAULT_ERROR_DESCRIPTIONS[code])
        model = UnprocessableResponse if code == 422 else ErrorResponse
        result[code] = {"model": model, "description": description}
    return result


def ok(model: Any, description: str, code: int = 200, headers: dict | None = None) -> dict[int | str, dict[str, Any]]:
    entry: dict[str, Any] = {"model": model, "description": description}
    if headers:
        entry["headers"] = headers
    return {code: entry}


X_CACHE_HEADER = {
    "X-Cache": {
        "description": "`hit` si la respuesta salió de la caché de Redis (TTL 5 min), `miss` si se calculó en MongoDB.",
        "schema": {"type": "string", "enum": ["hit", "miss"]},
    }
}

RATE_LIMIT = errors(429)

AUTH = (401,)
"""Errores de cualquier ruta que exige token."""

ROLE = (401, 403)
"""Errores de una ruta restringida a ciertos roles."""


OPENAPI_TAGS = [
    {"name": "Autenticación", "description": "Registro, inicio y cierre de sesión. El token JWT se envía como `Authorization: Bearer <token>` y la sesión vive en Redis (30 min)."},
    {"name": "Recintos", "description": "Espacios físicos con modelo genérico: secciones numeradas (filas y sillas), de mesas o generales (aforo). Escritura solo para administradores."},
    {"name": "Organizadores", "description": "Empresas que crean eventos, con su comisión y política de devoluciones."},
    {"name": "Eventos", "description": "Eventos y sus funciones (fecha, recinto y precios por sección). El listado y el detalle usan caché Redis de 5 minutos que se invalida al cambiar eventos o ventas."},
    {"name": "Disponibilidad", "description": "Estado en tiempo real de cada silla (libre, reservada, vendida) y del cupo de las zonas generales. Combina MongoDB con los bloqueos de Redis."},
    {"name": "Reservas", "description": "Reservas temporales de 10 minutos. Cada silla se bloquea en Redis con `SET NX`, así dos instancias de la API nunca la venden dos veces. Estados: activa, pagada, cancelada, expirada."},
    {"name": "Órdenes", "description": "Pago simulado de una reserva. Es idempotente: repetir la misma `idempotencyKey` devuelve la orden original."},
    {"name": "Usuarios", "description": "Consultas sobre las compras de un usuario."},
    {"name": "Boletas", "description": "Boletas emitidas al pagar, con QR y código firmado (HMAC). La validación en puerta acepta cada boleta una sola vez y registra los intentos de fraude."},
    {"name": "Lotes", "description": "Ampliación de cupos (preventa, ampliación, nueva sección o función). Cada lote genera su factura."},
    {"name": "Facturas", "description": "Facturas de los lotes, con la comisión de la plataforma."},
    {"name": "Devoluciones", "description": "Solicitudes de reembolso o cambio de función y su aprobación o rechazo por el organizador."},
    {"name": "Reportes", "description": "Reportes R-01 a R-13 calculados con agregaciones de MongoDB y guardados en Redis 5 minutos (cabecera `X-Cache`). Solo administrador y organizador."},
    {"name": "Health", "description": "Estado del servicio."},
]
