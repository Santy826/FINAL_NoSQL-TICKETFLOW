from __future__ import annotations

from datetime import date
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    nombre: str = Field(..., min_length=1, description="Nombre completo.", examples=["Juan Pérez"])
    correo: EmailStr = Field(..., description="Correo de acceso; debe ser único.", examples=["juan@correo.com"])
    contrasena: str = Field(..., min_length=6, description="Contraseña (mínimo 6 caracteres). Se guarda con hash bcrypt.", examples=["Segura123!"])
    fechaNacimiento: date = Field(..., description="Fecha de nacimiento (AAAA-MM-DD). Define la edad del comprador.", examples=["2000-05-15"])
    rol: Literal["comprador", "organizador", "administrador", "validador"] = Field(
        "comprador",
        description="Rol de la cuenta.",
    )


class UserOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador del usuario.", examples=["usr_1a2b3c4d"])
    nombre: str = Field(..., description="Nombre completo.")
    correo: str = Field(..., description="Correo de acceso.")
    fechaNacimiento: str = Field(..., description="Fecha de nacimiento (AAAA-MM-DD).")
    rol: str = Field(..., description="comprador, organizador, administrador o validador.")
    organizadorId: str | None = Field(None, description="Organizador al que pertenece (solo rol organizador).")

    model_config = {"populate_by_name": True}


class LoginRequest(BaseModel):
    correo: EmailStr = Field(..., description="Correo de la cuenta.", examples=["admin@ticketflow.com"])
    contrasena: str = Field(..., description="Contraseña.", examples=["Admin123!"])


class TokenResponse(BaseModel):
    access_token: str = Field(..., description="Token JWT para el encabezado `Authorization: Bearer`.")
    token_type: str = Field("bearer", description="Siempre `bearer`.")
    usuario: UserOut = Field(..., description="Datos del usuario autenticado.")
