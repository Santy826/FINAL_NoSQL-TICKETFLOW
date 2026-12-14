from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import DbDep, OptionalRedisDep, require_role
from app.api.docs import X_CACHE_HEADER, errors, ok
from app.schemas.event import EventCreate, EventOut, EventUpdate, FuncionCreate
from app.services import event_service

router = APIRouter(prefix="/api/v1/events", tags=["Eventos"])

NOT_FOUND = "Evento no encontrado."
INVALIDATES = " Invalida la caché de eventos y reportes en Redis."
STAFF = " Solo **organizador** o **administrador**."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Crear evento",
    description=(
        "Crea un evento en estado `borrador`, opcionalmente con funciones. Valida que el organizador y los "
        "recintos existan, que la ciudad coincida con la del recinto y que los precios sean de secciones del "
        "recinto. `atributos` es libre según la categoría." + INVALIDATES + STAFF
    ),
    responses={
        **ok(EventOut, "Evento creado en borrador.", 201),
        **errors(
            401, 403, 404, 422, 503,
            e404="Organizador o recinto no encontrado.",
            e422="Cuerpo inválido, ciudad distinta a la del recinto o precio de una sección que no existe.",
        ),
    },
)
def crear_evento(
    body: EventCreate,
    db: DbDep,
    redis_cli: OptionalRedisDep,
    _user=Depends(require_role("organizador", "administrador")),
):
    data = body.model_dump(mode="json")
    return event_service.crear_evento(db, data, redis_cli)


@router.get(
    "",
    summary="Listar eventos",
    description=(
        "Lista eventos con filtros opcionales. Es público. La respuesta se guarda en Redis "
        "(`event:list:{filtros}`, TTL 5 min) y se invalida al cambiar eventos o ventas; "
        "la cabecera `X-Cache` indica si vino de la caché."
    ),
    responses={**ok(list[EventOut], "Eventos que cumplen los filtros.", headers=X_CACHE_HEADER), **errors(503)},
)
def listar_eventos(
    response: Response,
    db: DbDep,
    redis_cli: OptionalRedisDep,
    categoria: str | None = Query(None, description="musica, comedia, teatro, deportivo, conferencia o festival."),
    estado: str | None = Query(None, description="borrador, publicado o cancelado.", examples=["publicado"]),
    ciudad: str | None = Query(None, description="Ciudad de alguna de sus funciones.", examples=["Cali"]),
):
    data, cache_status = event_service.listar_eventos(
        db, categoria=categoria, estado=estado, ciudad=ciudad, redis_cli=redis_cli,
    )
    response.headers["X-Cache"] = cache_status
    return data


@router.get(
    "/{event_id}",
    summary="Obtener evento",
    description=(
        "Devuelve un evento con sus funciones. Es público. Se guarda en Redis (`event:detail:{id}`, TTL 5 min); "
        "un 404 no se guarda. La cabecera `X-Cache` indica si vino de la caché."
    ),
    responses={**ok(EventOut, "Evento encontrado.", headers=X_CACHE_HEADER), **errors(404, 503, e404=NOT_FOUND)},
)
def obtener_evento(event_id: str, response: Response, db: DbDep, redis_cli: OptionalRedisDep):
    data, cache_status = event_service.obtener_evento_cache(db, event_id, redis_cli)
    response.headers["X-Cache"] = cache_status
    return data


@router.patch(
    "/{event_id}",
    summary="Actualizar evento",
    description="Actualiza nombre, categoría, restricción de edad o atributos. Las funciones se agregan con `POST /shows`." + INVALIDATES + STAFF,
    responses={**ok(EventOut, "Evento actualizado."), **errors(401, 403, 404, 422, 503, e404=NOT_FOUND)},
)
def actualizar_evento(
    event_id: str,
    body: EventUpdate,
    db: DbDep,
    redis_cli: OptionalRedisDep,
    _user=Depends(require_role("organizador", "administrador")),
):
    data = body.model_dump(exclude_none=True, mode="json")
    if not data:
        return event_service.obtener_evento(db, event_id)
    return event_service.actualizar_evento(db, event_id, data, redis_cli)


@router.patch(
    "/{event_id}/cancel",
    summary="Cancelar evento",
    description="Pasa el evento a `cancelado`; deja de aparecer en el listado de publicados." + INVALIDATES + STAFF,
    responses={**ok(EventOut, "Evento cancelado."), **errors(401, 403, 404, 503, e404="Evento no encontrado o ya cancelado.")},
)
def cancelar_evento(
    event_id: str,
    db: DbDep,
    redis_cli: OptionalRedisDep,
    _user=Depends(require_role("organizador", "administrador")),
):
    return event_service.cancelar_evento(db, event_id, redis_cli)


@router.patch(
    "/{event_id}/publish",
    summary="Publicar evento",
    description="Pasa el evento a `publicado`, visible para los compradores." + INVALIDATES + STAFF,
    responses={**ok(EventOut, "Evento publicado."), **errors(401, 403, 404, 503, e404=NOT_FOUND)},
)
def publicar_evento(
    event_id: str,
    db: DbDep,
    redis_cli: OptionalRedisDep,
    _user=Depends(require_role("organizador", "administrador")),
):
    return event_service.publicar_evento(db, event_id, redis_cli)


@router.post(
    "/{event_id}/shows",
    status_code=status.HTTP_201_CREATED,
    summary="Agregar funciones",
    description="Agrega una o más funciones (fecha, recinto, ciudad y precios) al evento; a cada una se le asigna `funcionId`." + INVALIDATES + STAFF,
    responses={
        **ok(EventOut, "Evento con las funciones agregadas.", 201),
        **errors(
            401, 403, 404, 422, 503,
            e404="Evento o recinto no encontrado.",
            e422="Ciudad distinta a la del recinto o precio de una sección que no existe.",
        ),
    },
)
def agregar_funciones(
    event_id: str,
    body: list[FuncionCreate],
    db: DbDep,
    redis_cli: OptionalRedisDep,
    _user=Depends(require_role("organizador", "administrador")),
):
    funciones = [f.model_dump(mode="json") for f in body]
    return event_service.agregar_funciones(db, event_id, funciones, redis_cli)
