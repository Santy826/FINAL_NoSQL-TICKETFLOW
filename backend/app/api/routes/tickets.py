from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, DbDep, RedisDep, require_role
from app.api.docs import errors, ok
from app.schemas.responses import TicketDetailOut, TicketRejectionResponse, TicketValidationOut
from app.schemas.ticket import TicketValidate
from app.services import ticket_service

router = APIRouter(prefix="/api/v1/tickets", tags=["Boletas"])
require_validator_or_admin = Depends(require_role("validador", "administrador"))


def _rejected(description: str) -> dict:
    return {"model": TicketRejectionResponse, "description": description}


@router.post(
    "/validate",
    summary="Validar boleta en puerta",
    description=(
        "Verifica la firma HMAC del código, que la boleta exista y esté `valida`, y la marca como `usada`. "
        "Un bloqueo en Redis impide que dos validaciones simultáneas de la misma boleta tengan éxito. "
        "**Todos** los intentos, aceptados o no, se registran en `validaciones` (reportes R-12 y R-13); "
        "por eso los errores 404, 409 y 422 incluyen el intento registrado en `detail.validacion`. "
        "Solo **validador** o **administrador**."
    ),
    responses={
        **ok(TicketValidationOut, "Boleta aceptada: queda marcada como usada."),
        **errors(401, 403, 503),
        404: _rejected("Código de boleta no encontrado (resultado `boleta_no_encontrada`)."),
        409: _rejected(
            "Boleta no válida: ya usada, devuelta o anulada (`ya_usada`, `boleta_devuelta`, `boleta_anulada`), "
            "o validación concurrente de la misma boleta (`validacion_concurrente`)."
        ),
        422: _rejected("Firma de boleta inválida: código alterado o falsificado (`firma_invalida`)."),
    },
)
def validate_ticket(
    body: TicketValidate,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
    _authorized=require_validator_or_admin,
):
    return ticket_service.validate(
        db,
        redis_cli,
        user,
        body.model_dump(mode="json"),
    )


@router.get(
    "/mine",
    summary="Mis boletas",
    description=(
        "Boletas del usuario autenticado, con el QR (imagen PNG en base64) y los datos del evento, "
        "la función y el recinto. Es la fuente de la sección *Mis boletas* del frontend."
    ),
    responses={**ok(list[TicketDetailOut], "Boletas del usuario."), **errors(401, 503)},
)
def get_my_tickets(db: DbDep, user: CurrentUser):
    return ticket_service.get_by_buyer(db, user["_id"], user)


@router.get(
    "/all",
    summary="Todas las boletas",
    description="Lista todas las boletas emitidas, con datos del evento. Solo **administrador** o **validador**.",
    responses={
        **ok(list[TicketDetailOut], "Boletas emitidas."),
        **errors(401, 403, 503, e403="Solo administradores y validadores pueden consultar todas las boletas."),
    },
)
def get_all_tickets(db: DbDep, user: CurrentUser):
    return ticket_service.get_all(db, user)


@router.get(
    "/{ticket_id}",
    summary="Obtener boleta",
    description="Devuelve una boleta con sus datos de evento. El comprador solo ve las suyas.",
    responses={
        **ok(TicketDetailOut, "Boleta encontrada."),
        **errors(401, 403, 404, 503, e403="La boleta pertenece a otro usuario.", e404="Boleta no encontrada."),
    },
)
def get_ticket(ticket_id: str, db: DbDep, user: CurrentUser):
    return ticket_service.get(db, ticket_id, user)
