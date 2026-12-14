from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

CATEGORIAS = Literal["musica", "comedia", "teatro", "deportivo", "conferencia", "festival"]


class FuncionCreate(BaseModel):
    fechaHora: datetime = Field(..., description="Fecha y hora con zona horaria (ISO 8601).", examples=["2027-01-23T20:00:00-05:00"])
    recintoId: str = Field(..., description="Recinto donde se realiza.", examples=["rec_03"])
    ciudad: str = Field(..., description="Debe coincidir con la ciudad del recinto.", examples=["Cali"])
    estado: Literal["abierta", "cerrada", "cancelada"] = Field("abierta", description="Estado de la función.")
    precios: dict[str, float] = Field(
        ...,
        description="Precio por código de sección del recinto. Una sección sin precio no se vende.",
        examples=[{"PLATEA": 180000, "BALCON": 120000, "GENERAL": 70000}],
    )


class EventCreate(BaseModel):
    nombre: str = Field(..., min_length=1, description="Nombre del evento.", examples=["Noche de Comedia en Vivo"])
    categoria: CATEGORIAS = Field(..., description="Categoría; se usa en el reporte R-07.", examples=["comedia"])
    organizadorId: str = Field(..., description="Organizador dueño del evento.", examples=["org_010"])
    restriccionEdad: int | None = Field(None, ge=0, description="Edad mínima para asistir.", examples=[18])
    atributos: dict = Field(default_factory=dict, description="Datos libres según la categoría (artistas, duración, género...).", examples=[{"artistas": ["Artista A"]}])
    funciones: list[FuncionCreate] = Field(default_factory=list, description="Funciones iniciales; se pueden agregar después.")


class EventUpdate(BaseModel):
    nombre: str | None = Field(None, description="Nuevo nombre.")
    categoria: CATEGORIAS | None = Field(None, description="Nueva categoría.")
    restriccionEdad: int | None = Field(None, description="Nueva edad mínima.")
    atributos: dict | None = Field(None, description="Reemplaza los atributos libres.")


class FuncionOut(BaseModel):
    funcionId: str = Field(..., description="Identificador de la función.", examples=["fn_rock_01"])
    fechaHora: str = Field(..., description="Fecha y hora (ISO 8601).")
    recintoId: str = Field(..., description="Recinto.")
    ciudad: str = Field(..., description="Ciudad.")
    estado: str = Field(..., description="abierta, cerrada o cancelada.")
    precios: dict[str, float] = Field(..., description="Precio por sección.")


class EventOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador del evento.", examples=["evt_rock_01"])
    nombre: str = Field(..., description="Nombre.")
    categoria: str = Field(..., description="Categoría.")
    organizadorId: str = Field(..., description="Organizador.")
    estado: str = Field(..., description="borrador, publicado o cancelado.")
    restriccionEdad: int | None = Field(None, description="Edad mínima.")
    atributos: dict = Field(..., description="Datos libres según la categoría.")
    funciones: list[FuncionOut] = Field(..., description="Funciones del evento.")

    model_config = {"populate_by_name": True}
