from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.dependencies import CurrentUser, DbDep, RedisDep, require_role
from app.api.docs import errors, ok
from app.schemas.order import OrderCreate, OrderOut
from app.services import order_service

router = APIRouter(prefix="/api/v1/orders", tags=["Órdenes"])
users_router = APIRouter(prefix="/api/v1/users", tags=["Usuarios"])
require_buyer_or_admin = Depends(require_role("comprador", "administrador"))


@router.post(
    "",
    status_code=201,
    summary="Pagar reserva (crear orden)",
    description=(
        "Paga una reserva activa con pago simulado, crea la orden y emite las boletas con QR. "
        "Es **idempotente**: la `idempotencyKey` se guarda en Redis y en un índice único de MongoDB, "
        "así que repetir la solicitud devuelve la misma orden con **200** en lugar de crear otra. "
        "Solo **comprador** o **administrador**, y solo sobre reservas propias."
    ),
    responses={
        **ok(OrderOut, "Orden creada y boletas emitidas.", 201),
        **ok(OrderOut, "Solicitud repetida con la misma idempotencyKey: se devuelve la orden ya creada.", 200),
        **errors(
            401, 403, 404, 409, 422, 503,
            e403="El rol no puede comprar o la reserva pertenece a otro usuario.",
            e404="Reserva o función no encontrada.",
            e409=(
                "La reserva ya no está activa o ya expiró, la clave de idempotencia se usó con otra "
                "reserva, o el mismo pago se está procesando en paralelo."
            ),
            e422="Cuerpo inválido o una sección de la reserva no tiene precio.",
        ),
    },
)
def pay_order(
    body: OrderCreate,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
    _authorized=require_buyer_or_admin,
):
    order, created = order_service.pay(
        db,
        redis_cli,
        user,
        body.model_dump(mode="json"),
    )
    return JSONResponse(
        status_code=201 if created else 200,
        content=order,
    )


@router.get(
    "/{order_id}",
    summary="Obtener orden",
    description="Devuelve una orden. El comprador solo ve las suyas; el administrador ve cualquiera.",
    responses={
        **ok(OrderOut, "Orden encontrada."),
        **errors(401, 403, 404, 503, e403="La orden pertenece a otro usuario.", e404="Orden no encontrada."),
    },
)
def get_order(order_id: str, db: DbDep, user: CurrentUser):
    return order_service.get(db, order_id, user)


@users_router.get(
    "/{buyer_id}/orders",
    summary="Órdenes de un comprador",
    description="Historial de compras de un usuario. Cada uno ve el suyo; el administrador puede ver el de cualquiera.",
    responses={
        **ok(list[OrderOut], "Órdenes del comprador."),
        **errors(401, 403, 503, e403="No puede consultar las órdenes de otro usuario."),
    },
)
def get_user_orders(buyer_id: str, db: DbDep, user: CurrentUser):
    return order_service.get_for_user(db, buyer_id, user)
