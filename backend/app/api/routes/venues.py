from fastapi import APIRouter, Depends, status

from app.api.dependencies import DbDep, get_current_user, require_role
from app.api.docs import errors, ok
from app.schemas.venue import VenueCreate, VenueOut, VenueUpdate
from app.services import venue_service

router = APIRouter(prefix="/api/v1/venues", tags=["Recintos"])

NOT_FOUND = "Recinto no encontrado."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Crear recinto",
    description=(
        "Registra un recinto con el modelo genérico de secciones: `numerada` (filas y sillas), "
        "`mesa` (mesas con capacidad) o `general` (aforo). Calcula `capacidad_total`. "
        "Solo **administrador**."
    ),
    responses={
        **ok(VenueOut, "Recinto creado.", 201),
        **errors(401, 403, 422, 503, e422="Esquema inválido o códigos de sección repetidos."),
    },
)
def crear_recinto(
    body: VenueCreate,
    db: DbDep,
    _user=Depends(require_role("administrador")),
):
    data = body.model_dump(mode="json")
    return venue_service.crear_recinto(db, data)


@router.get(
    "",
    summary="Listar recintos",
    description="Lista los recintos, con filtros opcionales por ciudad y tipo. Requiere sesión.",
    responses={**ok(list[VenueOut], "Recintos encontrados."), **errors(401, 503)},
)
def listar_recintos(
    db: DbDep,
    _user=Depends(get_current_user),
    ciudad: str | None = None,
    tipo: str | None = None,
):
    return venue_service.listar_recintos(db, ciudad=ciudad, tipo=tipo)


@router.get(
    "/{venue_id}",
    summary="Obtener recinto",
    description="Devuelve un recinto con todas sus secciones. Requiere sesión.",
    responses={**ok(VenueOut, "Recinto encontrado."), **errors(401, 404, 503, e404=NOT_FOUND)},
)
def obtener_recinto(
    venue_id: str,
    db: DbDep,
    _user=Depends(get_current_user),
):
    return venue_service.obtener_recinto(db, venue_id)


@router.patch(
    "/{venue_id}",
    summary="Actualizar recinto",
    description=(
        "Actualiza los campos enviados (los demás no cambian). Si se envían `secciones`, "
        "se reemplazan y se recalcula la capacidad. Solo **administrador**."
    ),
    responses={
        **ok(VenueOut, "Recinto actualizado."),
        **errors(401, 403, 404, 422, 503, e404=NOT_FOUND),
    },
)
def actualizar_recinto(
    venue_id: str,
    body: VenueUpdate,
    db: DbDep,
    _user=Depends(require_role("administrador")),
):
    data = body.model_dump(exclude_none=True, mode="json")
    if not data:
        return venue_service.obtener_recinto(db, venue_id)
    return venue_service.actualizar_recinto(db, venue_id, data)


@router.delete(
    "/{venue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar recinto",
    description="Elimina el recinto. Solo **administrador**.",
    responses={204: {"description": "Recinto eliminado. Sin cuerpo."}, **errors(401, 403, 404, 503, e404=NOT_FOUND)},
)
def eliminar_recinto(
    venue_id: str,
    db: DbDep,
    _user=Depends(require_role("administrador")),
):
    venue_service.eliminar_recinto(db, venue_id)
