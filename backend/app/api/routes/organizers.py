from fastapi import APIRouter, Depends, status

from app.api.dependencies import DbDep, get_current_user, require_role
from app.api.docs import errors, ok
from app.schemas.event import EventOut
from app.schemas.organizer import OrganizerCreate, OrganizerOut, OrganizerUpdate
from app.services import organizer_service

router = APIRouter(prefix="/api/v1/organizers", tags=["Organizadores"])

NOT_FOUND = "Organizador no encontrado."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Crear organizador",
    description="Registra una empresa organizadora con su comisión (%) y política de devoluciones. Solo **administrador**.",
    responses={
        **ok(OrganizerOut, "Organizador creado.", 201),
        **errors(401, 403, 409, 422, 503, e409="Ya existe un organizador con ese NIT."),
    },
)
def crear_organizador(
    body: OrganizerCreate,
    db: DbDep,
    _user=Depends(require_role("administrador")),
):
    data = body.model_dump(mode="json")
    return organizer_service.crear_organizador(db, data)


@router.get(
    "",
    summary="Listar organizadores",
    description="Lista todos los organizadores. Requiere sesión.",
    responses={**ok(list[OrganizerOut], "Organizadores registrados."), **errors(401, 503)},
)
def listar_organizadores(
    db: DbDep,
    _user=Depends(get_current_user),
):
    return organizer_service.listar_organizadores(db)


@router.get(
    "/{org_id}",
    summary="Obtener organizador",
    description="Devuelve un organizador. Requiere sesión.",
    responses={**ok(OrganizerOut, "Organizador encontrado."), **errors(401, 404, 503, e404=NOT_FOUND)},
)
def obtener_organizador(
    org_id: str,
    db: DbDep,
    _user=Depends(get_current_user),
):
    return organizer_service.obtener_organizador(db, org_id)


@router.patch(
    "/{org_id}",
    summary="Actualizar organizador",
    description="Actualiza los campos enviados. El NIT no se puede cambiar. Solo **administrador**.",
    responses={
        **ok(OrganizerOut, "Organizador actualizado."),
        **errors(401, 403, 404, 422, 503, e404=NOT_FOUND),
    },
)
def actualizar_organizador(
    org_id: str,
    body: OrganizerUpdate,
    db: DbDep,
    _user=Depends(require_role("administrador")),
):
    data = body.model_dump(exclude_none=True, mode="json")
    if not data:
        return organizer_service.obtener_organizador(db, org_id)
    return organizer_service.actualizar_organizador(db, org_id, data)


@router.delete(
    "/{org_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar organizador",
    description="Elimina el organizador. Solo **administrador**.",
    responses={204: {"description": "Organizador eliminado. Sin cuerpo."}, **errors(401, 403, 404, 503, e404=NOT_FOUND)},
)
def eliminar_organizador(
    org_id: str,
    db: DbDep,
    _user=Depends(require_role("administrador")),
):
    organizer_service.eliminar_organizador(db, org_id)


@router.get(
    "/{org_id}/events",
    summary="Eventos de un organizador",
    description="Lista todos los eventos del organizador, en cualquier estado. Requiere sesión.",
    responses={**ok(list[EventOut], "Eventos del organizador."), **errors(401, 404, 503, e404=NOT_FOUND)},
)
def listar_eventos_organizador(
    org_id: str,
    db: DbDep,
    _user=Depends(get_current_user),
):
    organizer_service.obtener_organizador(db, org_id)
    from app.repositories import event_repo
    return event_repo.find_by_organizer(db, org_id)
