from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ReservationItem(BaseModel):
    seccion: str = Field(..., min_length=1, description="Código de la sección.", examples=["NORTE"])
    silla: str | None = Field(None, min_length=1, description="Silla o mesa (secciones numeradas o de mesas). Omitir en zonas generales.", examples=["NORTE-1-5"])
    cantidad: int = Field(1, ge=1, description="Cupos en zonas generales; debe ser 1 cuando se indica silla.", examples=[1])


class ReservationCreate(BaseModel):
    funcionId: str = Field(..., min_length=1, description="Función a reservar.", examples=["fn_rock_01"])
    items: list[ReservationItem] = Field(..., min_length=1, description="Sillas o cupos a reservar.")


class ReservationOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador de la reserva.", examples=["res_1a2b3c4d"])
    funcionId: str = Field(..., description="Función reservada.")
    usuarioId: str = Field(..., description="Usuario que reservó.")
    items: list[dict] = Field(..., description="Sillas o cupos reservados (seccion, silla, cantidad).")
    estado: Literal["activa", "pagada", "cancelada", "expirada"] = Field(..., description="Estado de la reserva.")
    creadaEn: str = Field(..., description="Momento de creación (ISO 8601).")
    expiraEn: str = Field(..., description="Vencimiento: 10 minutos después de crearse.")

    model_config = {"populate_by_name": True}
