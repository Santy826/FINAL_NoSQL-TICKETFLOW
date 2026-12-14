from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class OrganizerCreate(BaseModel):
    razonSocial: str = Field(..., min_length=1, description="Razón social de la empresa.", examples=["Productora Eventos S.A.S."])
    nit: str = Field(..., min_length=1, description="NIT; debe ser único.", examples=["900123456-7"])
    contacto: EmailStr = Field(..., description="Correo de contacto.", examples=["contacto@productora.com"])
    telefono: str | None = Field(None, description="Teléfono.", examples=["+57 315 1234567"])
    comision: float = Field(..., ge=0, le=100, description="Comisión de la plataforma sobre los lotes (%).", examples=[10.0])
    politicaDevolucion: str = Field("sin_devolucion", description="Política de devoluciones.", examples=["hasta_48h_antes"])


class OrganizerUpdate(BaseModel):
    razonSocial: str | None = Field(None, description="Nueva razón social.")
    contacto: EmailStr | None = Field(None, description="Nuevo correo de contacto.")
    telefono: str | None = Field(None, description="Nuevo teléfono.")
    comision: float | None = Field(None, ge=0, le=100, description="Nueva comisión (%).")
    politicaDevolucion: str | None = Field(None, description="Nueva política de devoluciones.")


class OrganizerOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador del organizador.", examples=["org_prod_01"])
    razonSocial: str = Field(..., description="Razón social.")
    nit: str = Field(..., description="NIT.")
    contacto: str = Field(..., description="Correo de contacto.")
    telefono: str | None = Field(None, description="Teléfono.")
    comision: float = Field(..., description="Comisión (%).")
    politicaDevolucion: str = Field(..., description="Política de devoluciones.")

    model_config = {"populate_by_name": True}
