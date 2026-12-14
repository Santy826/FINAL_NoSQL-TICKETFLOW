from typing import Literal

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentUser, DbDep, RedisDep
from app.api.docs import errors, ok
from app.schemas.reservation import ReservationCreate, ReservationOut
from app.schemas.responses import ReservationListItem
from app.services import reservation_service

router = APIRouter(prefix="/api/v1/reservations", tags=["Reservas"])

NOT_FOUND = "Reserva no encontrada (o pertenece a otro usuario)."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Reservar sillas o cupos",
    description=(
        "Crea una reserva `activa` por **10 minutos**. Cada silla se bloquea en Redis con "
        "`SET lock:silla:{funcion}:{silla} NX EX 600`; los cupos generales se descuentan con un script Lua "
        "atómico. Si dos solicitudes, aunque lleguen a instancias distintas de la API, piden la misma silla, "
        "solo una obtiene 201 y la otra recibe 409. Requiere sesión."
    ),
    responses={
        **ok(ReservationOut, "Reserva creada; vence en `expiraEn`.", 201),
        **errors(
            401, 404, 409, 422, 503,
            e404="Función o recinto no encontrado.",
            e409="La silla no está disponible (vendida o reservada por otra persona) o no hay cupo suficiente.",
            e422="Sección o silla inválida, sillas repetidas, o se envió silla en una zona general.",
        ),
    },
)
def create_reservation(
    body: ReservationCreate,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
):
    return reservation_service.create(
        db,
        redis_cli,
        user["_id"],
        body.funcionId,
        [item.model_dump() for item in body.items],
    )


@router.get(
    "",
    summary="Listar reservas y sus estados",
    description=(
        "Lista reservas con su estado actual (`activa`, `pagada`, `cancelada`, `expirada`) y los datos del "
        "evento (agregación con `$lookup` a eventos). Antes de listar, las reservas activas vencidas pasan "
        "a `expirada` y liberan sus sillas.\n\n"
        "- `alcance=mias` (por defecto): reservas del usuario autenticado.\n"
        "- `alcance=todas`: el **administrador** ve todas y el **organizador** las de sus eventos."
    ),
    responses={
        **ok(list[ReservationListItem], "Reservas, de la más reciente a la más antigua (máximo 200)."),
        **errors(401, 403, 422, 503, e403="`alcance=todas` es solo para administrador u organizador."),
    },
)
def list_reservations(
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
    alcance: Literal["mias", "todas"] = Query("mias", description="`mias` o `todas` (solo administrador u organizador)."),
    estado: Literal["activa", "pagada", "cancelada", "expirada"] | None = Query(None, description="Filtra por estado."),
    funcion_id: str | None = Query(None, description="Filtra por función.", examples=["fn_rock_01"]),
):
    return reservation_service.list_reservations(db, redis_cli, user, alcance, estado, funcion_id)


@router.get(
    "/{reservation_id}",
    summary="Obtener reserva",
    description=(
        "Devuelve una reserva propia. Si estaba activa pero ya venció, se marca `expirada` y se liberan "
        "sus sillas en ese momento. El frontend la consulta cuando el temporizador llega a cero."
    ),
    responses={**ok(ReservationOut, "Reserva encontrada."), **errors(401, 404, 503, e404=NOT_FOUND)},
)
def get_reservation(reservation_id: str, db: DbDep, redis_cli: RedisDep, user: CurrentUser):
    return reservation_service.get(db, redis_cli, reservation_id, user["_id"])


@router.delete(
    "/{reservation_id}",
    summary="Cancelar reserva",
    description="Cancela una reserva propia activa, libera sus sillas y cupos en Redis e invalida la caché de reportes.",
    responses={
        **ok(ReservationOut, "Reserva cancelada (estado `cancelada`)."),
        **errors(401, 404, 409, 503, e404=NOT_FOUND, e409="La reserva ya no está activa o ya expiró."),
    },
)
def cancel_reservation(
    reservation_id: str,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
):
    return reservation_service.cancel(db, redis_cli, reservation_id, user["_id"])
