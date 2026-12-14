from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RefundCreate(BaseModel):
    boletaId: str = Field(..., min_length=1, description="Boleta válida a devolver.", examples=["bol_3cd8cd5b4359"])
    tipo: Literal["reembolso", "cambio_funcion"] = Field(..., description="Reembolso del dinero o cambio a otra función.")
    motivo: str = Field(..., min_length=3, description="Motivo de la solicitud.", examples=["No puedo asistir"])
    nuevaFuncionId: str | None = Field(None, min_length=1, description="Obligatorio en `cambio_funcion`.", examples=["fn_rock_02"])


class RefundReject(BaseModel):
    motivo: str = Field(..., min_length=3, description="Motivo del rechazo.", examples=["Fuera del plazo de devolución"])
