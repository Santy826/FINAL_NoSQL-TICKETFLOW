from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class TicketValidate(BaseModel):
    codigo: str = Field(..., min_length=1, description="Código leído del QR: `{boletaId}.{firma HMAC}`.", examples=["bol_3cd8cd5b4359.d169f6751ef2..."])
    puerta: str = Field(..., min_length=1, description="Puerta de ingreso (reporte R-13).", examples=["P1"])


class TicketOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador de la boleta.", examples=["bol_3cd8cd5b4359"])
    codigo: str = Field(..., description="Código firmado que contiene el QR.")
    firma: str = Field(..., description="Firma HMAC-SHA256 del identificador.")
    qr: str = Field(..., description="Imagen del QR como data URI PNG en base64.")
    ordenId: str = Field(..., description="Orden que la emitió.")
    compradorId: str = Field(..., description="Comprador.")
    funcionId: str = Field(..., description="Función.")
    seccion: str = Field(..., description="Sección.")
    silla: str | None = Field(None, description="Silla o mesa; nulo en zonas generales.")
    cantidad: int = Field(..., description="Siempre 1: se emite una boleta por persona.")
    precio: float = Field(..., description="Precio pagado.")
    estado: Literal["valida", "usada", "devuelta", "anulada"] = Field(..., description="Estado de la boleta.")
    emitidaEn: str = Field(..., description="Fecha de emisión (ISO 8601).")
    usadaEn: str | None = Field(None, description="Fecha de ingreso, si ya se validó.")

    model_config = {"populate_by_name": True}
