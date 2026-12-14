from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BatchCreate(BaseModel):
    tipo: Literal["preventa", "ampliacion", "nueva_seccion", "nueva_funcion"] = Field(..., description="Tipo de lote.")
    funcionId: str | None = Field(None, min_length=1, description="Función afectada (preventa, ampliacion, nueva_seccion).", examples=["fn_rock_01"])
    eventId: str | None = Field(None, min_length=1, description="Evento (obligatorio en nueva_funcion).", examples=["evt_rock_01"])
    seccion: str | None = Field(None, min_length=1, description="Sección general a ampliar o crear.", examples=["ORIENTAL"])
    cantidad: int = Field(..., ge=1, description="Cupos a agregar.", examples=[500])
    precio: float = Field(..., gt=0, description="Precio unitario de los cupos.", examples=[80000])


class NewSectionBatch(BaseModel):
    tipo: Literal["nueva_seccion"] = Field(..., description="Siempre nueva_seccion.")
    funcionId: str = Field(..., description="Función.")
    seccion: str = Field(..., description="Código de la sección nueva.")
    cantidad: int = Field(..., ge=1, description="Aforo de la sección.")
    precio: float = Field(..., gt=0, description="Precio unitario.")
