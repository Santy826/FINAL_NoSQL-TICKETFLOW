from fastapi import APIRouter, Depends, status

from app.api.dependencies import CurrentUser, DbDep, RedisDep, require_role
from app.api.docs import errors, ok
from app.schemas.batch import BatchCreate
from app.schemas.responses import BatchCreatedOut, InvoiceOut
from app.services import batch_service

router = APIRouter(prefix="/api/v1/batches", tags=["Lotes"])
invoices_router = APIRouter(prefix="/api/v1/invoices", tags=["Facturas"])
require_batch_role = Depends(require_role("organizador", "administrador"))
require_invoice_role = Depends(require_role("organizador", "administrador"))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Crear lote de cupos",
    description=(
        "Agrega cupos a una función: `preventa` y `ampliacion` (zonas generales existentes), "
        "`nueva_seccion` (sección general nueva en la función) o `nueva_funcion` (función nueva del evento). "
        "Actualiza el contador de cupo en Redis, genera la factura con la comisión del organizador "
        "e invalida la caché de reportes. Solo **organizador** (de sus eventos) o **administrador**."
    ),
    responses={
        **ok(BatchCreatedOut, "Lote y factura creados.", 201),
        **errors(
            401, 403, 404, 422, 503,
            e403="El rol no puede crear lotes, el usuario no tiene organizador o el evento es de otro organizador.",
            e404="Evento, función, recinto u organizador no encontrado.",
            e422="Faltan datos según el tipo de lote (funcionId, eventId, seccion) o la sección no admite ese tipo.",
        ),
    },
)
def create_batch(
    body: BatchCreate,
    db: DbDep,
    redis_cli: RedisDep,
    user: CurrentUser,
    _authorized=require_batch_role,
):
    return batch_service.create(
        db,
        redis_cli,
        user,
        body.model_dump(exclude_none=True),
    )


@invoices_router.get(
    "",
    summary="Listar facturas",
    description="El administrador ve todas las facturas; el organizador, solo las suyas.",
    responses={
        **ok(list[InvoiceOut], "Facturas visibles para el usuario."),
        **errors(401, 403, 503, e403="El rol no tiene acceso o el usuario no está asociado a un organizador."),
    },
)
def list_invoices(
    db: DbDep,
    user: CurrentUser,
    _authorized=require_invoice_role,
):
    return batch_service.list_invoices(db, user)
