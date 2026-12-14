from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import DbDep, RedisDep, require_role
from app.api.docs import X_CACHE_HEADER, errors, ok
from app.schemas import responses as r
from app.services import report_service

router = APIRouter(
    prefix="/api/v1/reports",
    tags=["Reportes"],
)
report_roles = Depends(require_role("administrador", "organizador"))

COMMON = (
    "\n\nSe calcula con una agregación de MongoDB y se guarda en Redis 5 minutos "
    "(`report:{nombre}:{filtros}`); ventas, reservas, devoluciones y cambios de eventos invalidan la caché. "
    "Solo **administrador** u **organizador**."
)
REPORT_ERRORS = errors(401, 403, 422, 503, e422="Parámetros de consulta inválidos.")

DESDE = Query(None, description="Fecha inicial (ISO 8601), inclusive.", examples=["2027-01-01"])
HASTA = Query(None, description="Fecha final (ISO 8601), inclusive.", examples=["2027-01-31T23:59:59"])
EVENTO = Query(None, description="ID de evento o de función.", examples=["evt_rock_01"])
FUNCION = Query(None, description="ID de la función.", examples=["fn_rock_01"])


def _docs(model, description: str) -> dict:
    return {**ok(model, description, headers=X_CACHE_HEADER), **REPORT_ERRORS}


def _respond(response: Response, result: tuple[list | dict, str]):
    data, cache_status = result
    response.headers["X-Cache"] = cache_status
    return data


@router.get(
    "/occupancy",
    summary="R-01 Ocupación por función y sección",
    description=(
        "Capacidad, vendidas, reservadas, disponibles y porcentaje de ocupación de cada sección de cada función. "
        "Pipeline sobre `eventos`: `$unwind` funciones → `$lookup` recintos → `$unwind` secciones → "
        "`$lookup` boletas y reservas activas." + COMMON
    ),
    responses=_docs(list[r.OccupancyRow], "Una fila por función y sección."),
)
def occupancy(
    response: Response,
    db: DbDep,
    redis_cli: RedisDep,
    funcion_id: str | None = FUNCION,
    seccion: str | None = Query(None, description="Código de sección.", examples=["NORTE"]),
    _user=report_roles,
):
    return _respond(response, report_service.occupancy(db, redis_cli, funcion_id, seccion))


@router.get(
    "/inventory-value",
    summary="R-02 Valor del inventario",
    description="Valor de lo que falta por vender: precio de la sección × unidades disponibles, por función y sección." + COMMON,
    responses=_docs(list[r.InventoryRow], "Una fila por función y sección."),
)
def inventory_value(response: Response, db: DbDep, redis_cli: RedisDep, funcion_id: str | None = FUNCION, _user=report_roles):
    return _respond(response, report_service.inventory_value(db, redis_cli, funcion_id))


@router.get(
    "/sales",
    summary="R-03 Boletas vendidas por rango de fechas",
    description=(
        "Órdenes, boletas e ingresos por día, excluyendo órdenes reembolsadas. `evento_id` acepta el ID del "
        "evento (se resuelve con `$lookup` a eventos) o el de una función." + COMMON
    ),
    responses=_docs(list[r.SalesRow], "Una fila por día."),
)
def sales(
    response: Response,
    db: DbDep,
    redis_cli: RedisDep,
    desde: str | None = DESDE,
    hasta: str | None = HASTA,
    evento_id: str | None = EVENTO,
    _user=report_roles,
):
    return _respond(response, report_service.sales(db, redis_cli, desde, hasta, evento_id))


@router.get(
    "/organizers",
    summary="R-04 Organizadores y eventos",
    description="Cada organizador con la lista de sus eventos y su estado (`$lookup` a eventos)." + COMMON,
    responses=_docs(list[r.OrganizerEventsRow], "Una fila por organizador."),
)
def organizers(response: Response, db: DbDep, redis_cli: RedisDep, _user=report_roles):
    return _respond(response, report_service.organizers(db, redis_cli))


@router.get(
    "/show-availability",
    summary="R-05 Disponibilidad por evento y función",
    description="Totales de capacidad, vendidas, reservadas y disponibles por función, con el detalle por sección (`$group` + `$push`)." + COMMON,
    responses=_docs(list[r.ShowAvailabilityRow], "Una fila por función."),
)
def show_availability(
    response: Response,
    db: DbDep,
    redis_cli: RedisDep,
    evento_id: str | None = Query(None, description="ID del evento.", examples=["evt_rock_01"]),
    _user=report_roles,
):
    return _respond(response, report_service.show_availability(db, redis_cli, evento_id))


@router.get(
    "/buyers-by-age",
    summary="R-06 Compradores por rango de edad",
    description=(
        "Compradores distintos e ingresos en cinco rangos fijos (menores de 18, 18–25, 26–35, 36–50, más de 50), "
        "con `$bucket` sobre la edad guardada en cada orden." + COMMON
    ),
    responses=_docs(list[r.AgeRangeRow], "Siempre cinco filas, una por rango."),
)
def buyers_by_age(
    response: Response,
    db: DbDep,
    redis_cli: RedisDep,
    desde: str | None = DESDE,
    hasta: str | None = HASTA,
    evento_id: str | None = EVENTO,
    _user=report_roles,
):
    return _respond(response, report_service.buyers_by_age(db, redis_cli, desde, hasta, evento_id))


@router.get(
    "/top-seats",
    summary="R-08 Sillas más vendidas",
    description="Sillas y mesas con más boletas válidas o usadas, sumando todas las funciones." + COMMON,
    responses=_docs(list[r.TopSeatRow], "Ranking de sillas, de mayor a menor."),
)
def top_seats(
    response: Response,
    db: DbDep,
    redis_cli: RedisDep,
    limite: int = Query(10, ge=1, le=100, description="Cantidad de sillas en el ranking (1–100)."),
    _user=report_roles,
):
    return _respond(response, report_service.top_seats(db, redis_cli, limite))


@router.get(
    "/sales-by-type",
    summary="R-07 Ventas por tipo de evento",
    description="Boletas e ingresos por categoría de evento, con desglose por edad del comprador. Excluye órdenes reembolsadas." + COMMON,
    responses=_docs(list[r.SalesByTypeRow], "Una fila por categoría, ordenadas por ingresos."),
)
def sales_by_event_type(response: Response, db: DbDep, redis_cli: RedisDep, _user=report_roles):
    return _respond(response, report_service.sales_by_event_type(db, redis_cli))


@router.get(
    "/revenue",
    summary="R-09 Ingresos por organizador",
    description="Ventas brutas, devoluciones aprobadas e ingreso neto por organizador (`$lookup` a devoluciones y organizadores)." + COMMON,
    responses=_docs(list[r.RevenueRow], "Una fila por organizador."),
)
def revenue(response: Response, db: DbDep, redis_cli: RedisDep, _user=report_roles):
    return _respond(response, report_service.revenue(db, redis_cli))


@router.get(
    "/low-sales",
    summary="R-10 Eventos próximos con baja venta",
    description="Funciones de los próximos `dias` días, no canceladas, con ocupación menor al 30 %." + COMMON,
    responses=_docs(list[r.LowSalesRow], "Funciones en riesgo, de menor a mayor ocupación."),
)
def low_sales(
    response: Response,
    db: DbDep,
    redis_cli: RedisDep,
    dias: int = Query(15, ge=1, le=365, description="Ventana de días hacia adelante (1–365)."),
    _user=report_roles,
):
    return _respond(response, report_service.low_sales(db, redis_cli, dias))


@router.get(
    "/refunds",
    summary="R-11 Devoluciones",
    description="Cantidad y monto de devoluciones por estado (pendiente, aprobada, rechazada)." + COMMON,
    responses=_docs(list[r.RefundsRow], "Una fila por estado."),
)
def refunds(response: Response, db: DbDep, redis_cli: RedisDep, desde: str | None = DESDE, hasta: str | None = HASTA, _user=report_roles):
    return _respond(response, report_service.refunds(db, redis_cli, desde, hasta))


@router.get(
    "/fraud-attempts",
    summary="R-12 Intentos de fraude",
    description=(
        "Validaciones rechazadas (firma inválida, boleta usada, devuelta, anulada, inexistente o validación "
        "concurrente) agrupadas por evento, puerta y resultado." + COMMON
    ),
    responses=_docs(list[r.FraudRow], "Una fila por evento, puerta y tipo de intento."),
)
def fraud_attempts(response: Response, db: DbDep, redis_cli: RedisDep, _user=report_roles):
    return _respond(response, report_service.fraud_attempts(db, redis_cli))


@router.get(
    "/attendance",
    summary="R-13 Asistencia",
    description="Asistentes e inasistentes por función, e ingresos por puerta y franja horaria (`$facet`)." + COMMON,
    responses=_docs(list[r.AttendanceFacet], "Un único elemento con las dos vistas: `porFuncion` y `porPuerta`."),
)
def attendance(response: Response, db: DbDep, redis_cli: RedisDep, funcion_id: str | None = FUNCION, _user=report_roles):
    return _respond(response, report_service.attendance(db, redis_cli, funcion_id))
