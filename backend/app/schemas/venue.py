from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class FilaSchema(BaseModel):
    fila: str = Field(..., description="Nombre de la fila.", examples=["A"])
    sillas: int = Field(..., gt=0, description="Número de sillas de la fila (se numeran desde 1).", examples=[20])


class MesaSchema(BaseModel):
    mesa: str = Field(..., description="Identificador de la mesa.", examples=["M1"])
    capacidad: int = Field(..., gt=0, description="Personas por mesa.", examples=[6])


class SeccionNumerada(BaseModel):
    codigo: str = Field(..., description="Código único de la sección en el recinto.", examples=["PLATEA"])
    tipo: Literal["numerada"] = Field("numerada", description="Se vende por silla (sección, fila, número).")
    filas: list[FilaSchema] = Field(..., min_length=1, description="Filas con su cantidad de sillas.")


class SeccionMesa(BaseModel):
    codigo: str = Field(..., description="Código único de la sección en el recinto.", examples=["PRINCIPAL"])
    tipo: Literal["mesa"] = Field("mesa", description="Se vende por mesa completa.")
    mesas: list[MesaSchema] = Field(..., min_length=1, description="Mesas con su capacidad.")


class SeccionGeneral(BaseModel):
    codigo: str = Field(..., description="Código único de la sección en el recinto.", examples=["GENERAL"])
    tipo: Literal["general"] = Field("general", description="Se vende por cupo, sin silla asignada.")
    capacidad: int = Field(..., gt=0, description="Aforo de la zona.", examples=[300])


SeccionSchema = SeccionNumerada | SeccionMesa | SeccionGeneral


class VenueCreate(BaseModel):
    nombre: str = Field(..., min_length=1, description="Nombre del recinto.", examples=["Teatro Municipal"])
    tipo: str = Field(..., description="Tipo libre: teatro, estadio, sala_comedia...", examples=["teatro"])
    ciudad: str = Field(..., description="Ciudad; las funciones deben realizarse en ella.", examples=["Cali"])
    direccion: str | None = Field(None, description="Dirección.", examples=["Cra 5 # 6-32"])
    secciones: list[SeccionSchema] = Field(..., min_length=1, description="Secciones numeradas, de mesas o generales.")


class VenueUpdate(BaseModel):
    nombre: str | None = Field(None, description="Nuevo nombre.")
    tipo: str | None = Field(None, description="Nuevo tipo.")
    ciudad: str | None = Field(None, description="Nueva ciudad.")
    direccion: str | None = Field(None, description="Nueva dirección.")
    secciones: list[SeccionSchema] | None = Field(None, description="Reemplaza todas las secciones.")


class VenueOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador del recinto.", examples=["rec_teatro_01"])
    nombre: str = Field(..., description="Nombre del recinto.")
    tipo: str = Field(..., description="Tipo de recinto.")
    ciudad: str = Field(..., description="Ciudad.")
    direccion: str | None = Field(None, description="Dirección.")
    secciones: list[dict] = Field(..., description="Secciones tal como se registraron.")
    capacidad_total: int = Field(0, description="Suma de sillas, capacidad de mesas y aforos.")

    model_config = {"populate_by_name": True}
