from fastapi import APIRouter

from app.api.dependencies import DbDep, RedisDep
from app.api.docs import errors, ok
from app.schemas.responses import AvailabilityOut, SeatsOut
from app.services import reservation_service

router = APIRouter(prefix="/api/v1/shows", tags=["Disponibilidad"])

SHOW_NOT_FOUND = "Función o recinto no encontrado."


@router.get(
    "/{show_id}/availability",
    summary="Disponibilidad de una función",
    description=(
        "Estado de cada sección de la función. En secciones numeradas y de mesas incluye cada silla "
        "(`libre`, `reservada`, `vendida`), combinando boletas y reservas de MongoDB con los bloqueos "
        "`lock:silla:*` de Redis. En zonas generales usa el contador de cupo `cupo:*` de Redis. "
        "Es público: no requiere sesión. Es la fuente del mapa de sillas del frontend."
    ),
    responses={**ok(AvailabilityOut, "Disponibilidad por sección."), **errors(404, 503, e404=SHOW_NOT_FOUND)},
)
def get_availability(show_id: str, db: DbDep, redis_cli: RedisDep):
    return reservation_service.availability(db, show_id, redis_cli)


@router.get(
    "/{show_id}/seats",
    summary="Sillas de una función",
    description="Vista plana de la disponibilidad: todas las sillas y mesas en una lista, más las zonas generales. Pública.",
    responses={**ok(SeatsOut, "Sillas y zonas generales."), **errors(404, 503, e404=SHOW_NOT_FOUND)},
)
def get_seats(show_id: str, db: DbDep, redis_cli: RedisDep):
    return reservation_service.seats(db, show_id, redis_cli)
