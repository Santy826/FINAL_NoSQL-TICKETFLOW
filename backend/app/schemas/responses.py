"""Modelos de respuesta usados solo para documentar la API en Swagger.

Describen la forma real de los documentos que devuelven los servicios.
Las rutas los declaran en ``responses=`` (ver app/api/docs.py), por lo que
no filtran ni validan la salida.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.reservation import ReservationOut
from app.schemas.ticket import TicketOut

_ALIAS = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------- generales
class HealthOut(BaseModel):
    status: str = Field(..., description="Siempre `ok` si el proceso responde.", examples=["ok"])
    service: str = Field(..., description="Nombre del servicio.", examples=["TicketFlow API"])


# ------------------------------------------------------------ disponibilidad
class SeatState(BaseModel):
    silla: str = Field(..., description="Identificador de la silla o mesa: SECCION-FILA-NUMERO o SECCION-MESA.", examples=["NORTE-1-5"])
    estado: Literal["libre", "reservada", "vendida"] = Field(..., description="Estado actual, combinando MongoDB y los bloqueos de Redis.")


class SectionAvailability(BaseModel):
    seccion: str = Field(..., description="Código de la sección.", examples=["NORTE"])
    tipo: Literal["numerada", "mesa", "general"] = Field(..., description="Cómo se vende la sección.")
    capacidad: int = Field(..., description="Sillas o mesas (numerada, mesa) o aforo (general).")
    disponibles: int = Field(..., description="Unidades libres en este momento.")
    reservadas: int = Field(..., description="Unidades en reservas activas.")
    vendidas: int = Field(..., description="Unidades con boleta válida o usada.")
    sillas: list[SeatState] | None = Field(None, description="Estado de cada silla o mesa. No aparece en secciones generales.")


class AvailabilityOut(BaseModel):
    funcionId: str = Field(..., description="Función consultada.", examples=["fn_rock_01"])
    secciones: list[SectionAvailability] = Field(..., description="Disponibilidad por sección del recinto.")


class GeneralZone(BaseModel):
    seccion: str = Field(..., description="Código de la zona general.")
    disponibles: int = Field(..., description="Cupos libres.")
    capacidad: int = Field(..., description="Aforo total.")


class SeatsOut(BaseModel):
    funcionId: str = Field(..., description="Función consultada.")
    sillas: list[SeatState] = Field(..., description="Todas las sillas y mesas numeradas de la función.")
    zonasGenerales: list[GeneralZone] = Field(..., description="Zonas sin silla asignada.")


# ------------------------------------------------------------------ reservas
class ReservationListItem(ReservationOut):
    eventoId: str | None = Field(None, description="Evento al que pertenece la función.")
    eventoNombre: str | None = Field(None, description="Nombre del evento.")
    fechaHora: str | None = Field(None, description="Fecha y hora de la función (ISO 8601).")
    ciudad: str | None = Field(None, description="Ciudad de la función.")
    precios: dict[str, float] | None = Field(None, description="Precio por sección de la función, para calcular el total.")


# ------------------------------------------------------------------- boletas
class TicketDetailOut(TicketOut):
    eventoDisponible: bool | None = Field(None, description="Falso si el evento o la función ya no existen.")
    eventoId: str | None = Field(None, description="Evento de la boleta.")
    eventoNombre: str | None = Field(None, description="Nombre del evento.")
    eventoCategoria: str | None = Field(None, description="Categoría del evento.")
    eventoFechaHora: str | None = Field(None, description="Fecha y hora de la función.")
    recintoId: str | None = Field(None, description="Recinto de la función.")
    recintoNombre: str | None = Field(None, description="Nombre del recinto.")
    recintoCiudad: str | None = Field(None, description="Ciudad del recinto.")


class ValidationRecord(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador del intento.")
    boletaId: str | None = Field(None, description="Boleta encontrada; nulo si el código no existe.")
    codigoPresentado: str = Field(..., description="Código leído en la puerta.")
    resultado: str = Field(
        ...,
        description="aceptada, ya_usada, boleta_devuelta, boleta_anulada, firma_invalida, validacion_concurrente o boleta_no_encontrada.",
    )
    puerta: str = Field(..., description="Puerta de ingreso.")
    validadorId: str | None = Field(None, description="Usuario que validó.")
    fecha: str = Field(..., description="Momento del intento (ISO 8601).")
    model_config = _ALIAS


class TicketValidationOut(BaseModel):
    resultado: Literal["aceptada"] = Field(..., description="La boleta quedó marcada como usada.")
    boleta: TicketOut = Field(..., description="Boleta actualizada (estado `usada`).")
    validacion: ValidationRecord = Field(..., description="Registro del intento, usado por los reportes R-12 y R-13.")


class TicketRejectionDetail(BaseModel):
    detail: str = Field(..., description="Motivo del rechazo.", examples=["Boleta no válida"])
    resultado: str | None = Field(None, description="Resultado registrado (ya_usada, boleta_devuelta, boleta_anulada).")
    validacion: ValidationRecord = Field(..., description="Intento registrado para auditoría y para el reporte de fraude.")


class TicketRejectionResponse(BaseModel):
    """Error de validación en puerta: incluye el intento registrado."""

    detail: TicketRejectionDetail = Field(..., description="Motivo del rechazo y el intento registrado.")


# ------------------------------------------------------------ lotes/facturas
class BatchRecord(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador del lote.")
    tipo: Literal["preventa", "ampliacion", "nueva_seccion", "nueva_funcion"] = Field(..., description="Tipo de lote.")
    funcionId: str | None = Field(None, description="Función afectada.")
    eventId: str | None = Field(None, description="Evento afectado.")
    organizadorId: str = Field(..., description="Organizador dueño del evento.")
    seccion: str | None = Field(None, description="Sección ampliada o creada.")
    cantidad: int = Field(..., description="Cupos agregados.")
    precio: float = Field(..., description="Precio unitario de los cupos.")
    estado: str = Field(..., description="Estado del lote.")
    creadoPor: str = Field(..., description="Usuario que creó el lote.")
    creadoEn: str = Field(..., description="Fecha de creación (ISO 8601).")
    model_config = _ALIAS


class InvoiceOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador de la factura.")
    loteId: str = Field(..., description="Lote facturado.")
    organizadorId: str = Field(..., description="Organizador facturado.")
    subtotal: float = Field(..., description="Precio × cantidad del lote.")
    comisionPorcentaje: float = Field(..., description="Comisión pactada con el organizador (%).")
    comision: float = Field(..., description="Valor de la comisión.")
    totalOrganizador: float = Field(..., description="Subtotal menos comisión.")
    estado: str = Field(..., description="Estado de la factura.")
    fechaEmision: str = Field(..., description="Fecha de emisión (ISO 8601).")
    model_config = _ALIAS


class BatchCreatedOut(BaseModel):
    lote: BatchRecord = Field(..., description="Lote creado.")
    factura: InvoiceOut = Field(..., description="Factura generada para el lote.")


# --------------------------------------------------------------- devoluciones
class RefundOut(BaseModel):
    id: str = Field(..., alias="_id", description="Identificador de la devolución.")
    ordenId: str = Field(..., description="Orden de la boleta.")
    boletaId: str = Field(..., description="Boleta devuelta.")
    compradorId: str = Field(..., description="Comprador que solicita.")
    tipo: Literal["reembolso", "cambio_funcion"] = Field(..., description="Reembolso del dinero o cambio a otra función.")
    motivo: str = Field(..., description="Motivo de la solicitud.")
    nuevaFuncionId: str | None = Field(None, description="Función destino en un cambio de función.")
    monto: float = Field(..., description="Valor a devolver (precio de la boleta).")
    estado: Literal["pendiente", "aprobada", "rechazada"] = Field(..., description="Estado de la solicitud.")
    solicitadaEn: str = Field(..., description="Fecha de la solicitud (ISO 8601).")
    procesadaEn: str | None = Field(None, description="Fecha de aprobación o rechazo.")
    procesadaPor: str | None = Field(None, description="Usuario que la procesó.")
    motivoRechazo: str | None = Field(None, description="Motivo del rechazo, si aplica.")
    funcionOrigenId: str | None = Field(None, description="Cambio de función aprobado: función original.")
    funcionDestinoId: str | None = Field(None, description="Cambio de función aprobado: función nueva.")
    model_config = _ALIAS


# ------------------------------------------------------------------ reportes
class OccupancySection(BaseModel):
    seccion: str = Field(..., description="Código de la sección.")
    tipo: str | None = Field(None, description="numerada, mesa o general.")
    capacidad: int = Field(..., description="Capacidad de la sección (personas en mesas).")
    vendidas: int = Field(..., description="Unidades vendidas (boletas válidas o usadas).")
    reservadas: int = Field(..., description="Unidades en reservas activas no vencidas.")
    ocupadas: int = Field(..., description="Vendidas + reservadas.")
    disponibles: int = Field(..., description="Capacidad − ocupadas.")
    ocupacionPorcentaje: float = Field(..., description="Ocupadas / capacidad × 100, con dos decimales.")


class OccupancyRow(OccupancySection):
    funcionId: str = Field(..., description="Función.")


class InventoryRow(BaseModel):
    funcionId: str = Field(..., description="Función.")
    seccion: str = Field(..., description="Código de la sección.")
    tipo: str | None = Field(None, description="numerada, mesa o general.")
    precio: float = Field(..., description="Precio de la sección en la función.")
    vendidas: int = Field(..., description="Unidades vendidas.")
    reservadas: int = Field(..., description="Unidades reservadas.")
    disponibles: int = Field(..., description="Unidades disponibles.")
    valorInventario: float = Field(..., description="Precio × disponibles: lo que falta por vender.")


class SalesRow(BaseModel):
    fecha: str = Field(..., alias="_id", description="Día de la venta (AAAA-MM-DD).")
    ordenes: int = Field(..., description="Órdenes distintas del día.")
    boletas: int = Field(..., description="Boletas vendidas (suma de cantidades).")
    ingresos: float = Field(..., description="Suma de subtotales.")
    model_config = _ALIAS


class OrganizerEventRef(BaseModel):
    id: str = Field(..., description="Evento.")
    nombre: str | None = Field(None, description="Nombre del evento.")
    estado: str | None = Field(None, description="Estado del evento.")


class OrganizerEventsRow(BaseModel):
    id: str = Field(..., alias="_id", description="Organizador.")
    razonSocial: str | None = Field(None, description="Razón social.")
    nit: str | None = Field(None, description="NIT.")
    comision: float | None = Field(None, description="Comisión (%).")
    eventos: list[OrganizerEventRef] = Field(..., description="Eventos del organizador ($lookup a eventos).")
    model_config = _ALIAS


class ShowAvailabilityRow(BaseModel):
    eventoId: str = Field(..., description="Evento.")
    nombreEvento: str | None = Field(None, description="Nombre del evento.")
    funcionId: str = Field(..., description="Función.")
    ciudad: str | None = Field(None, description="Ciudad.")
    fechaHora: str | None = Field(None, description="Fecha y hora de la función.")
    recinto: str | None = Field(None, description="Nombre del recinto.")
    capacidad: int = Field(..., description="Capacidad total de la función.")
    vendidas: int = Field(..., description="Total vendido.")
    reservadas: int = Field(..., description="Total reservado.")
    ocupadas: int = Field(..., description="Vendidas + reservadas.")
    disponibles: int = Field(..., description="Total disponible.")
    ocupacionPorcentaje: float = Field(..., description="Ocupación de la función (%).")
    secciones: list[OccupancySection] = Field(..., description="Detalle por sección.")


class AgeRangeRow(BaseModel):
    rango: Literal["menores de 18", "18 a 25", "26 a 35", "36 a 50", "mas de 50"] = Field(..., description="Rango de edad ($bucket).")
    compradores: int = Field(..., description="Compradores distintos del rango.")
    ingresos: float = Field(..., description="Ingresos del rango.")


class SeatKey(BaseModel):
    seccion: str = Field(..., description="Sección.")
    silla: str = Field(..., description="Silla o mesa.")


class TopSeatRow(BaseModel):
    id: SeatKey = Field(..., alias="_id", description="Silla agrupada.")
    ventas: int = Field(..., description="Veces que se vendió (en todas las funciones).")
    model_config = _ALIAS


class AgeSales(BaseModel):
    edadComprador: int | None = Field(None, description="Edad del comprador al comprar.")
    boletas: int = Field(..., description="Boletas.")
    ingresos: float = Field(..., description="Ingresos.")


class SalesByTypeRow(BaseModel):
    categoria: str | None = Field(None, alias="_id", description="Categoría del evento.")
    boletas: int = Field(..., description="Boletas vendidas de la categoría.")
    ingresos: float = Field(..., description="Ingresos de la categoría.")
    porEdad: list[AgeSales] = Field(..., description="Desglose por edad del comprador.")
    model_config = _ALIAS


class RevenueRow(BaseModel):
    organizadorId: str | None = Field(None, alias="_id", description="Organizador.")
    ventasBrutas: float = Field(..., description="Suma de órdenes pagadas o reembolsadas.")
    reembolsos: float = Field(..., description="Devoluciones aprobadas.")
    ingresoNeto: float = Field(..., description="Ventas brutas − reembolsos.")
    organizador: dict | None = Field(None, description="Documento del organizador ($lookup).")
    model_config = _ALIAS


class LowSalesRow(BaseModel):
    eventoId: str = Field(..., description="Evento.")
    nombre: str | None = Field(None, description="Nombre del evento.")
    funcionId: str = Field(..., description="Función.")
    fechaHora: str | None = Field(None, description="Fecha y hora de la función.")
    capacidad: int = Field(..., description="Capacidad total.")
    vendidas: int = Field(..., description="Vendidas.")
    reservadas: int = Field(..., description="Reservadas.")
    disponibles: int = Field(..., description="Disponibles.")
    ocupacionPorcentaje: float = Field(..., description="Ocupación (%), siempre menor a 30.")


class RefundsRow(BaseModel):
    estado: str = Field(..., alias="_id", description="Estado de la devolución.")
    cantidad: int = Field(..., description="Número de solicitudes.")
    monto: float = Field(..., description="Suma de montos.")
    model_config = _ALIAS


class FraudKey(BaseModel):
    eventoId: str | None = Field(None, description="Evento (nulo si el código no existía).")
    evento: str | None = Field(None, description="Nombre del evento.")
    puerta: str | None = Field(None, description="Puerta.")
    resultado: str = Field(..., description="Tipo de intento rechazado.")


class FraudRow(BaseModel):
    id: FraudKey = Field(..., alias="_id", description="Agrupación por evento, puerta y resultado.")
    intentos: int = Field(..., description="Número de intentos.")
    model_config = _ALIAS


class AttendanceByShow(BaseModel):
    funcionId: str = Field(..., description="Función.")
    vendidas: int = Field(..., description="Boletas válidas o usadas.")
    asistentes: int = Field(..., description="Boletas con validación aceptada.")
    inasistentes: int = Field(..., description="Vendidas − asistentes.")


class AttendanceByGate(BaseModel):
    funcionId: str = Field(..., description="Función.")
    puerta: str | None = Field(None, description="Puerta de ingreso.")
    franjaHoraria: str | None = Field(None, description="Hora del ingreso (00–23, UTC).")
    asistentes: int = Field(..., description="Ingresos en la franja.")


class AttendanceFacet(BaseModel):
    porFuncion: list[AttendanceByShow] = Field(..., description="Asistencia por función.")
    porPuerta: list[AttendanceByGate] = Field(..., description="Ingresos por puerta y franja horaria.")
