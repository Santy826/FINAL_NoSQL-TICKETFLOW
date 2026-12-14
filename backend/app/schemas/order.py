from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    reservaId: str = Field(..., min_length=1, description="Reserva activa a pagar.", examples=["res_1a2b3c4d"])
    idempotencyKey: str = Field(..., min_length=1, description="Clave única del intento de pago; repetirla devuelve la misma orden.", examples=["pago-7f3c2a"])
    metodoPago: Literal["simulado"] = Field("simulado", description="Solo se admite pago simulado.")


class OrderItem(BaseModel):
    seccion: str = Field(..., description="Sección.")
    silla: str | None = Field(None, description="Silla o mesa; nulo en zonas generales.")
    cantidad: int = Field(..., ge=1, description="Unidades.")
    precioUnitario: float = Field(..., description="Precio de la sección al momento de pagar.")
    subtotal: float = Field(..., description="precioUnitario × cantidad.")


class OrderOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador de la orden.", examples=["ord_1a2b3c4d"])
    idempotencyKey: str = Field(..., description="Clave de idempotencia del pago.")
    reservaId: str = Field(..., description="Reserva pagada.")
    compradorId: str = Field(..., description="Comprador.")
    funcionId: str = Field(..., description="Función.")
    organizadorId: str = Field(..., description="Organizador del evento.")
    categoria: str = Field(..., description="Categoría del evento (copiada para los reportes).")
    edadComprador: int | None = Field(None, description="Edad del comprador al pagar (reporte R-06).")
    items: list[OrderItem] = Field(..., description="Detalle de lo comprado.")
    subtotal: float = Field(..., description="Total de la orden.")
    estado: Literal["pendiente", "pagada", "fallida", "reembolsada", "cancelada"] = Field(..., description="Estado de la orden.")
    metodoPago: str = Field(..., description="Método de pago.")
    fechaCreacion: str = Field(..., description="Fecha del pago (ISO 8601).")

    model_config = {"populate_by_name": True}
