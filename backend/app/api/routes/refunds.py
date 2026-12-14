from fastapi import APIRouter, Depends, status

from app.api.dependencies import CurrentUser, DbDep, RedisDep, require_role
from app.api.docs import errors, ok
from app.schemas.refund import RefundCreate, RefundReject
from app.schemas.responses import RefundOut
from app.services import refund_service

router = APIRouter(prefix="/api/v1/refunds", tags=["Devoluciones"])
approval_roles = Depends(require_role("organizador", "administrador"))

NOT_FOUND = "Devolución no encontrada."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Solicitar devolución",
    description=(
        "El comprador pide el `reembolso` de una boleta válida o el `cambio_funcion` a otra función "
        "del mismo evento (requiere `nuevaFuncionId`). Se aplica la política del organizador. "
        "Queda `pendiente` hasta que el organizador la procese."
    ),
    responses={
        **ok(RefundOut, "Solicitud creada en estado pendiente.", 201),
        **errors(
            401, 403, 404, 409, 422, 503,
            e403="La boleta pertenece a otro usuario.",
            e404="Boleta, función u organizador no encontrado.",
            e409=(
                "La boleta no está válida, ya tiene una solicitud pendiente, o la política del organizador "
                "no lo permite (`sin_devolucion`, o menos de 48 h antes con `hasta_48h_antes`)."
            ),
            e422="Cuerpo inválido o cambio de función sin nuevaFuncionId.",
        ),
    },
)
def create_refund(
    body: RefundCreate,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
):
    return refund_service.create(
        db,
        redis_cli,
        user,
        body.model_dump(exclude_none=True),
    )


@router.get(
    "/{refund_id}",
    summary="Obtener devolución",
    description="El comprador ve sus solicitudes; el organizador, las de sus eventos; el administrador, todas.",
    responses={
        **ok(RefundOut, "Solicitud encontrada."),
        **errors(401, 403, 404, 503, e403="La devolución pertenece a otro usuario u organizador.", e404=NOT_FOUND),
    },
)
def get_refund(refund_id: str, db: DbDep, user: CurrentUser):
    return refund_service.get(db, refund_id, user)


@router.patch(
    "/{refund_id}/approve",
    summary="Aprobar devolución",
    description=(
        "Marca la boleta como `devuelta`, libera su silla (bloqueo de Redis) o su cupo general, "
        "y pasa la orden a `reembolsada`. En un cambio de función registra `funcionOrigenId` y "
        "`funcionDestinoId`. Invalida la caché de reportes. "
        "Solo **organizador** (de sus eventos) o **administrador**."
    ),
    responses={
        **ok(RefundOut, "Devolución aprobada."),
        **errors(
            401, 403, 404, 409, 422, 503,
            e403="El rol no puede aprobar o la devolución es de otro organizador.",
            e404=NOT_FOUND,
            e409="La devolución ya fue procesada o la boleta ya no está disponible.",
            e422="La devolución de cambio de función no incluye nuevaFuncionId.",
        ),
    },
)
def approve_refund(
    refund_id: str,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
    _authorized=approval_roles,
):
    return refund_service.approve(db, redis_cli, refund_id, user)


@router.patch(
    "/{refund_id}/reject",
    summary="Rechazar devolución",
    description="Marca la solicitud como `rechazada` con un motivo. La boleta sigue válida. Solo **organizador** o **administrador**.",
    responses={
        **ok(RefundOut, "Devolución rechazada."),
        **errors(
            401, 403, 404, 409, 422, 503,
            e403="El rol no puede rechazar o la devolución es de otro organizador.",
            e404=NOT_FOUND,
            e409="La devolución ya fue procesada.",
        ),
    },
)
def reject_refund(
    refund_id: str,
    body: RefundReject,
    db: DbDep,
    user: CurrentUser,
    _authorized=approval_roles,
):
    return refund_service.reject(db, refund_id, user, body.motivo)
