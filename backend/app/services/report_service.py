from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from bson import ObjectId
from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder


REPORT_CACHE_TTL_SECONDS = 300
EVENT_CACHE_TTL_SECONDS = 300


def _cache_key(name: str, filters: dict) -> str:
    clean = {key: str(value) for key, value in sorted(filters.items()) if value not in (None, "")}
    return f"report:{name}:{urlencode(clean)}"


def cached_json(redis_cli, key: str, ttl: int, compute) -> tuple:
    """Patrón cache-aside: busca en Redis; si no está, calcula y guarda con TTL.

    Devuelve (datos, "hit" | "miss"). Si Redis no está disponible, calcula
    directamente desde MongoDB. El resultado se normaliza a JSON para que
    un "hit" y un "miss" respondan exactamente igual.
    """
    try:
        cached = redis_cli.get(key) if redis_cli is not None else None
    except Exception:
        cached = None
    if isinstance(cached, (str, bytes, bytearray)) and cached:
        try:
            return json.loads(cached), "hit"
        except ValueError:
            pass

    result = jsonable_encoder(compute(), custom_encoder={ObjectId: str})
    if redis_cli is not None:
        try:
            redis_cli.set(key, json.dumps(result, default=str), ex=ttl)
        except Exception:
            pass
    return result, "miss"


def execute(db, redis_cli, name: str, filters: dict, pipeline: list[dict]) -> tuple[list | dict, str]:
    def compute():
        try:
            collection = getattr(db, name_to_collection(name))
            return list(collection.aggregate(pipeline))
        except AttributeError:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Base de datos no disponible",
            )

    return cached_json(redis_cli, _cache_key(name, filters), REPORT_CACHE_TTL_SECONDS, compute)


def name_to_collection(name: str) -> str:
    collections = {
        "occupancy": "eventos",
        "inventory-value": "eventos",
        "sales": "ordenes",
        "organizers": "organizadores",
        "show-availability": "eventos",
        "buyers-by-age": "ordenes",
        "top-seats": "boletas",
        "sales-by-type": "ordenes",
        "revenue": "ordenes",
        "low-sales": "eventos",
        "refunds": "devoluciones",
        "fraud-attempts": "validaciones",
        "attendance": "boletas",
    }
    return collections[name]


def invalidate(db, redis_cli, pattern: str = "report:*") -> int:
    try:
        patterns = [pattern]
        if pattern == "report:*":
            patterns = ["report:*", "event:*"]
        keys = []
        for current_pattern in patterns:
            keys.extend(list(redis_cli.scan_iter(match=current_pattern)))
        keys = list(dict.fromkeys(keys))
        if keys:
            redis_cli.delete(*keys)
        return len(keys)
    except Exception:
        return 0


def _to_date(expr) -> dict:
    return {"$convert": {"input": expr, "to": "date", "onError": None, "onNull": None}}


def _has_seat(expr) -> dict:
    return {"$and": [{"$eq": [{"$type": expr}, "string"]}, {"$ne": [expr, ""]}]}


def _quantity(expr) -> dict:
    return {"$toInt": {"$ifNull": [expr, 1]}}


def _table_capacity_sum(ids_expr) -> dict:
    return {"$sum": {"$map": {
        "input": {"$filter": {
            "input": "$_capMesas",
            "as": "m",
            "cond": {"$in": ["$$m.k", ids_expr]},
        }},
        "as": "m",
        "in": "$$m.v",
    }}}


def _section_usage_stages(now: datetime) -> list[dict]:
    """Calcula capacidad, vendidas, reservadas y disponibles de cada sección.

    Espera documentos con ``funcionId`` y ``_sec`` (la sección del recinto).
    Cruza con ``boletas`` (válidas o usadas) y ``reservas`` activas no expiradas.
    """
    codigo = "$_sec.codigo"
    expira = _to_date("$expiraEn")
    return [
        {"$set": {
            "_sillas": {"$switch": {
                "branches": [
                    {
                        "case": {"$eq": ["$_sec.tipo", "numerada"]},
                        "then": {"$reduce": {
                            "input": {"$ifNull": ["$_sec.filas", []]},
                            "initialValue": [],
                            "in": {"$concatArrays": ["$$value", {"$map": {
                                "input": {"$range": [1, {"$add": [
                                    {"$toInt": {"$ifNull": ["$$this.sillas", 0]}}, 1,
                                ]}]},
                                "as": "n",
                                "in": {"$concat": [
                                    codigo, "-", {"$toString": "$$this.fila"},
                                    "-", {"$toString": "$$n"},
                                ]},
                            }}]},
                        }},
                    },
                    {
                        "case": {"$eq": ["$_sec.tipo", "mesa"]},
                        "then": {"$map": {
                            "input": {"$ifNull": ["$_sec.mesas", []]},
                            "as": "m",
                            "in": {"$concat": [codigo, "-", {"$toString": "$$m.mesa"}]},
                        }},
                    },
                ],
                "default": [],
            }},
            "_capMesas": {"$map": {
                "input": {"$ifNull": ["$_sec.mesas", []]},
                "as": "m",
                "in": {
                    "k": {"$concat": [codigo, "-", {"$toString": "$$m.mesa"}]},
                    "v": {"$toInt": {"$ifNull": ["$$m.capacidad", 0]}},
                },
            }},
        }},
        {"$lookup": {
            "from": "boletas",
            "let": {"f": "$funcionId", "s": codigo},
            "pipeline": [
                {"$match": {"$expr": {"$and": [
                    {"$eq": ["$funcionId", "$$f"]},
                    {"$eq": ["$seccion", "$$s"]},
                    {"$in": ["$estado", ["valida", "usada"]]},
                ]}}},
                {"$project": {"_id": 0, "silla": 1, "cantidad": 1}},
            ],
            "as": "_boletas",
        }},
        {"$lookup": {
            "from": "reservas",
            "let": {"f": "$funcionId", "s": codigo},
            "pipeline": [
                {"$match": {"$expr": {"$and": [
                    {"$eq": ["$funcionId", "$$f"]},
                    {"$eq": ["$estado", "activa"]},
                    {"$or": [{"$eq": [expira, None]}, {"$gt": [expira, now]}]},
                ]}}},
                {"$unwind": "$items"},
                {"$replaceWith": "$items"},
                {"$match": {"$expr": {"$eq": ["$seccion", "$$s"]}}},
                {"$project": {"_id": 0, "silla": 1, "cantidad": 1}},
            ],
            "as": "_reservas",
        }},
        {"$set": {
            "_tieneSillas": {"$gt": [{"$size": "$_sillas"}, 0]},
            "_vendSillasTodas": {"$setUnion": [{"$map": {
                "input": {"$filter": {"input": "$_boletas", "as": "b", "cond": _has_seat("$$b.silla")}},
                "as": "b",
                "in": "$$b.silla",
            }}]},
            "_resSillasTodas": {"$setUnion": [{"$map": {
                "input": {"$filter": {"input": "$_reservas", "as": "r", "cond": _has_seat("$$r.silla")}},
                "as": "r",
                "in": "$$r.silla",
            }}]},
            "_vendGeneral": {"$sum": {"$map": {
                "input": {"$filter": {"input": "$_boletas", "as": "b", "cond": {"$not": [_has_seat("$$b.silla")]}}},
                "as": "b",
                "in": _quantity("$$b.cantidad"),
            }}},
            "_resGeneral": {"$sum": {"$map": {
                "input": {"$filter": {"input": "$_reservas", "as": "r", "cond": {"$not": [_has_seat("$$r.silla")]}}},
                "as": "r",
                "in": _quantity("$$r.cantidad"),
            }}},
        }},
        {"$set": {
            "_vendSillas": {"$setIntersection": ["$_vendSillasTodas", "$_sillas"]},
            "_resSillas": {"$setDifference": [
                {"$setIntersection": ["$_resSillasTodas", "$_sillas"]},
                "$_vendSillasTodas",
            ]},
        }},
        {"$set": {
            "capacidad": {"$cond": [
                "$_tieneSillas",
                {"$cond": [
                    {"$eq": ["$_sec.tipo", "mesa"]},
                    {"$sum": "$_capMesas.v"},
                    {"$size": "$_sillas"},
                ]},
                {"$toInt": {"$ifNull": ["$_sec.capacidad", 0]}},
            ]},
            "vendidas": {"$cond": [
                "$_tieneSillas",
                {"$cond": [
                    {"$eq": ["$_sec.tipo", "mesa"]},
                    _table_capacity_sum("$_vendSillas"),
                    {"$size": "$_vendSillas"},
                ]},
                "$_vendGeneral",
            ]},
            "reservadas": {"$cond": [
                "$_tieneSillas",
                {"$cond": [
                    {"$eq": ["$_sec.tipo", "mesa"]},
                    _table_capacity_sum("$_resSillas"),
                    {"$size": "$_resSillas"},
                ]},
                "$_resGeneral",
            ]},
        }},
        {"$set": {
            "ocupadas": {"$add": ["$vendidas", "$reservadas"]},
            "disponibles": {"$max": [
                {"$subtract": ["$capacidad", {"$add": ["$vendidas", "$reservadas"]}]}, 0,
            ]},
        }},
        {"$set": {
            "ocupacionPorcentaje": _percentage("$ocupadas", "$capacidad"),
        }},
    ]


def _percentage(part: str, total: str) -> dict:
    return {"$cond": [
        {"$gt": [total, 0]},
        {"$round": [{"$multiply": [{"$divide": [part, total]}, 100]}, 2]},
        0.0,
    ]}


def _function_sections_pipeline(
    now: datetime,
    event_match: dict | None = None,
    function_match: dict | None = None,
    seccion: str | None = None,
) -> list[dict]:
    """eventos -> una fila por (función, sección del recinto) con su ocupación."""
    pipeline: list[dict] = []
    if event_match:
        pipeline.append({"$match": event_match})
    pipeline.append({"$unwind": "$funciones"})
    pipeline.append({"$match": {
        "funciones.funcionId": {"$nin": [None, ""]},
        **(function_match or {}),
    }})
    pipeline += [
        {"$lookup": {
            "from": "recintos",
            "localField": "funciones.recintoId",
            "foreignField": "_id",
            "as": "_recinto",
        }},
        {"$unwind": "$_recinto"},
        {"$unwind": "$_recinto.secciones"},
        {"$set": {"funcionId": "$funciones.funcionId", "_sec": "$_recinto.secciones"}},
    ]
    if seccion:
        pipeline.append({"$match": {"_sec.codigo": seccion}})
    pipeline += _section_usage_stages(now)
    return pipeline


SECTION_FIELDS = {
    "seccion": "$_sec.codigo",
    "tipo": "$_sec.tipo",
    "capacidad": 1,
    "vendidas": 1,
    "reservadas": 1,
    "ocupadas": 1,
    "disponibles": 1,
    "ocupacionPorcentaje": 1,
}


def _group_by_function_stages() -> list[dict]:
    """Agrupa las filas por sección en una fila por función con totales."""
    return [
        {"$group": {
            "_id": {"eventoId": "$_id", "funcionId": "$funcionId"},
            "nombreEvento": {"$first": "$nombre"},
            "ciudad": {"$first": "$funciones.ciudad"},
            "fechaHora": {"$first": "$funciones.fechaHora"},
            "recinto": {"$first": "$_recinto.nombre"},
            "capacidad": {"$sum": "$capacidad"},
            "vendidas": {"$sum": "$vendidas"},
            "reservadas": {"$sum": "$reservadas"},
            "disponibles": {"$sum": "$disponibles"},
            "secciones": {"$push": {
                "seccion": "$_sec.codigo",
                "tipo": "$_sec.tipo",
                "capacidad": "$capacidad",
                "vendidas": "$vendidas",
                "reservadas": "$reservadas",
                "ocupadas": "$ocupadas",
                "disponibles": "$disponibles",
                "ocupacionPorcentaje": "$ocupacionPorcentaje",
            }},
        }},
        {"$set": {"ocupadas": {"$add": ["$vendidas", "$reservadas"]}}},
        {"$set": {"ocupacionPorcentaje": _percentage("$ocupadas", "$capacidad")}},
    ]


def _event_function_lookup_stages(evento_id: str) -> list[dict]:
    """Filtra órdenes por función o por evento (las órdenes guardan funcionId)."""
    return [
        {"$lookup": {
            "from": "eventos",
            "let": {"f": "$funcionId"},
            "pipeline": [
                {"$match": {"$expr": {"$in": ["$$f", {"$ifNull": ["$funciones.funcionId", []]}]}}},
                {"$project": {"_id": 1}},
            ],
            "as": "_evento",
        }},
        {"$match": {"$or": [{"funcionId": evento_id}, {"_evento._id": evento_id}]}},
        {"$unset": "_evento"},
    ]


def event_list_key(filters: dict | None = None) -> str:
    clean = {key: str(value) for key, value in sorted((filters or {}).items()) if value not in (None, "")}
    return f"event:list:{urlencode(clean)}"


def event_detail_key(event_id: str) -> str:
    return f"event:detail:{event_id}"


def get_cached_events(db, redis_cli, filters: dict | None = None):
    clean_filters = filters or {}
    return cached_json(
        redis_cli,
        event_list_key(clean_filters),
        EVENT_CACHE_TTL_SECONDS,
        lambda: list(db.eventos.find(clean_filters)),
    )


def get_cached_event(db, redis_cli, event_id: str):
    def compute():
        event = db.eventos.find_one({"_id": event_id})
        if not event:
            # No se guarda en caché: un 404 no debe quedar memorizado.
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Evento no encontrado")
        return event

    return cached_json(redis_cli, event_detail_key(event_id), EVENT_CACHE_TTL_SECONDS, compute)


def occupancy(db, redis_cli, funcion_id: str | None = None, seccion: str | None = None) -> tuple[list, str]:
    function_match = {"funciones.funcionId": funcion_id} if funcion_id else None
    pipeline = _function_sections_pipeline(
        datetime.now(UTC),
        event_match=function_match,
        function_match=function_match,
        seccion=seccion,
    )
    pipeline.append({"$project": {"_id": 0, "funcionId": 1, **SECTION_FIELDS}})
    return execute(db, redis_cli, "occupancy", {"funcionId": funcion_id, "seccion": seccion}, pipeline)


def inventory_value(db, redis_cli, funcion_id: str | None = None) -> tuple[list, str]:
    function_match = {"funciones.funcionId": funcion_id} if funcion_id else None
    pipeline = _function_sections_pipeline(
        datetime.now(UTC),
        event_match=function_match,
        function_match=function_match,
    )
    pipeline += [
        {"$set": {"precio": {"$let": {
            "vars": {"p": {"$first": {"$filter": {
                "input": {"$objectToArray": {"$ifNull": ["$funciones.precios", {}]}},
                "as": "p",
                "cond": {"$eq": ["$$p.k", "$_sec.codigo"]},
            }}}},
            "in": {"$toDouble": {"$ifNull": ["$$p.v", 0]}},
        }}}},
        {"$project": {
            "_id": 0,
            "funcionId": 1,
            "seccion": "$_sec.codigo",
            "tipo": "$_sec.tipo",
            "precio": 1,
            "vendidas": 1,
            "reservadas": 1,
            "disponibles": 1,
            "valorInventario": {"$multiply": ["$precio", "$disponibles"]},
        }},
    ]
    return execute(db, redis_cli, "inventory-value", {"funcionId": funcion_id}, pipeline)


def sales(db, redis_cli, desde: str | None = None, hasta: str | None = None, evento_id: str | None = None) -> tuple[list, str]:
    match: dict = {"estado": {"$ne": "reembolsada"}}
    if desde or hasta:
        match["fechaCreacion"] = {}
        if desde:
            match["fechaCreacion"]["$gte"] = desde
        if hasta:
            match["fechaCreacion"]["$lte"] = hasta
    pipeline = [
        {"$match": match},
        {"$unwind": "$items"},
        {"$group": {
            "_id": {"$substrBytes": ["$fechaCreacion", 0, 10]},
            "ordenes": {"$addToSet": "$_id"},
            "boletas": {"$sum": {"$ifNull": ["$items.cantidad", 1]}},
            "ingresos": {"$sum": "$items.subtotal"},
        }},
        {"$project": {
            "_id": 1,
            "ordenes": {"$size": "$ordenes"},
            "boletas": 1,
            "ingresos": 1,
        }},
        {"$sort": {"_id": 1}},
    ]
    if evento_id:
        pipeline[1:1] = _event_function_lookup_stages(evento_id)
    return execute(db, redis_cli, "sales", {"desde": desde, "hasta": hasta, "eventoId": evento_id}, pipeline)


def organizers(db, redis_cli) -> tuple[list, str]:
    pipeline = [
        {"$lookup": {
            "from": "eventos",
            "localField": "_id",
            "foreignField": "organizadorId",
            "as": "eventos",
        }},
        {"$project": {
            "_id": 1,
            "razonSocial": 1,
            "nit": 1,
            "comision": 1,
            "eventos": {
                "$map": {
                    "input": "$eventos",
                    "as": "evento",
                    "in": {"id": "$$evento._id", "nombre": "$$evento.nombre", "estado": "$$evento.estado"},
                },
            },
        }},
    ]
    return execute(db, redis_cli, "organizers", {}, pipeline)


def show_availability(db, redis_cli, evento_id: str | None = None) -> tuple[list, str]:
    pipeline = _function_sections_pipeline(
        datetime.now(UTC),
        event_match={"_id": evento_id} if evento_id else None,
    )
    pipeline += _group_by_function_stages()
    pipeline += [
        {"$project": {
            "_id": 0,
            "eventoId": "$_id.eventoId",
            "nombreEvento": 1,
            "funcionId": "$_id.funcionId",
            "ciudad": 1,
            "fechaHora": 1,
            "recinto": 1,
            "capacidad": 1,
            "vendidas": 1,
            "reservadas": 1,
            "ocupadas": 1,
            "disponibles": 1,
            "ocupacionPorcentaje": 1,
            "secciones": 1,
        }},
        {"$sort": {"eventoId": 1, "fechaHora": 1, "funcionId": 1}},
    ]
    return execute(db, redis_cli, "show-availability", {"eventoId": evento_id}, pipeline)


def buyers_by_age(db, redis_cli, desde: str | None = None, hasta: str | None = None, evento_id: str | None = None) -> tuple[list, str]:
    match: dict = {"edadComprador": {"$ne": None}}
    if desde:
        match["fechaCreacion"] = {"$gte": desde}
    if hasta:
        match.setdefault("fechaCreacion", {})["$lte"] = hasta
    pipeline = [
        {"$match": match},
        *(_event_function_lookup_stages(evento_id) if evento_id else []),
        {"$sort": {"fechaCreacion": -1}},
        {"$group": {
            "_id": "$compradorId",
            "edad": {"$first": "$edadComprador"},
            "ingresos": {"$sum": "$subtotal"},
        }},
        {"$bucket": {
            "groupBy": "$edad",
            "boundaries": [0, 18, 26, 36, 51, 200],
            "default": "otro",
            "output": {
                "compradores": {"$sum": 1},
                "ingresos": {"$sum": "$ingresos"},
            },
        }},
    ]
    result = execute(db, redis_cli, "buyers-by-age", {"desde": desde, "hasta": hasta, "eventoId": evento_id}, pipeline)
    data, status = result
    labels = ["menores de 18", "18 a 25", "26 a 35", "36 a 50", "mas de 50"]
    buckets = {row["_id"]: row for row in data if "_id" in row}
    converted = []
    boundaries = [0, 18, 26, 36]
    for index, boundary in enumerate(boundaries):
        row = buckets.get(boundary, {})
        converted.append({
            "rango": labels[index],
            "compradores": row.get("compradores", 0),
            "ingresos": row.get("ingresos", 0),
        })
    over50_rows = [
        buckets.get(51, {}),
        buckets.get(200, {}),
        buckets.get("otro", {}),
    ]
    converted.append({
        "rango": "mas de 50",
        "compradores": sum(row.get("compradores", 0) for row in over50_rows),
        "ingresos": sum(row.get("ingresos", 0) for row in over50_rows),
    })
    return converted, status


def top_seats(db, redis_cli, limite: int = 10) -> tuple[list, str]:
    limite = min(max(limite, 1), 100)
    pipeline = [
        {"$match": {"estado": {"$in": ["valida", "usada"]}}},
        {"$match": {"silla": {"$type": "string", "$ne": ""}}},
        {"$group": {"_id": {"seccion": "$seccion", "silla": "$silla"}, "ventas": {"$sum": 1}}},
        {"$sort": {"ventas": -1}},
        {"$limit": limite},
    ]
    return execute(db, redis_cli, "top-seats", {"limite": limite}, pipeline)


def sales_by_event_type(db, redis_cli) -> tuple[list, str]:
    pipeline = [
        {"$match": {"estado": {"$ne": "reembolsada"}}},
        {"$unwind": "$items"},
        {"$group": {
            "_id": {"categoria": "$categoria", "edad": "$edadComprador"},
            "boletas": {"$sum": {"$ifNull": ["$items.cantidad", 1]}},
            "ingresos": {"$sum": "$items.subtotal"},
        }},
        {"$group": {
            "_id": "$_id.categoria",
            "boletas": {"$sum": "$boletas"},
            "ingresos": {"$sum": "$ingresos"},
            "porEdad": {"$push": {
                "edadComprador": "$_id.edad",
                "boletas": "$boletas",
                "ingresos": "$ingresos",
            }},
        }},
        {"$sort": {"ingresos": -1}},
    ]
    return execute(db, redis_cli, "sales-by-type", {}, pipeline)


def revenue(db, redis_cli) -> tuple[list, str]:
    pipeline = [
        {"$match": {"estado": {"$in": ["pagada", "reembolsada"]}}},
        {"$lookup": {
            "from": "devoluciones",
            "localField": "_id",
            "foreignField": "ordenId",
            "as": "devoluciones",
        }},
        {"$set": {
            "devolucionesAprobadas": {
                "$filter": {
                    "input": "$devoluciones",
                    "as": "devolucion",
                    "cond": {"$eq": ["$$devolucion.estado", "aprobada"]},
                },
            },
        }},
        {"$project": {
            "organizadorId": 1,
            "subtotal": 1,
            "devolucionMonto": {"$sum": "$devolucionesAprobadas.monto"},
        }},
        {"$group": {
            "_id": "$organizadorId",
            "ventasBrutas": {"$sum": "$subtotal"},
            "reembolsos": {"$sum": "$devolucionMonto"},
        }},
        {"$lookup": {
            "from": "organizadores",
            "localField": "_id",
            "foreignField": "_id",
            "as": "organizador",
        }},
        {"$project": {
            "_id": 1,
            "ventasBrutas": 1,
            "reembolsos": 1,
            "ingresoNeto": {"$subtract": ["$ventasBrutas", "$reembolsos"]},
            "organizador": {"$arrayElemAt": ["$organizador", 0]},
        }},
    ]
    return execute(db, redis_cli, "revenue", {}, pipeline)


def low_sales(db, redis_cli, dias: int = 15) -> tuple[list, str]:
    dias = min(max(dias, 1), 365)
    now = datetime.now(UTC)
    limit = now + timedelta(days=dias)
    fecha = _to_date("$funciones.fechaHora")
    pipeline = _function_sections_pipeline(
        now,
        event_match={"estado": {"$ne": "cancelado"}},
        function_match={
            "funciones.estado": {"$nin": ["cancelada", "cancelado"]},
            "$expr": {"$and": [{"$gte": [fecha, now]}, {"$lte": [fecha, limit]}]},
        },
    )
    pipeline += _group_by_function_stages()
    pipeline += [
        {"$match": {"ocupacionPorcentaje": {"$lt": 30}}},
        {"$project": {
            "_id": 0,
            "eventoId": "$_id.eventoId",
            "nombre": "$nombreEvento",
            "funcionId": "$_id.funcionId",
            "fechaHora": 1,
            "capacidad": 1,
            "vendidas": 1,
            "reservadas": 1,
            "disponibles": 1,
            "ocupacionPorcentaje": 1,
        }},
        {"$sort": {"ocupacionPorcentaje": 1, "fechaHora": 1}},
    ]
    return execute(db, redis_cli, "low-sales", {"dias": dias}, pipeline)


def refunds(db, redis_cli, desde: str | None = None, hasta: str | None = None) -> tuple[list, str]:
    match: dict = {}
    if desde or hasta:
        date_match = {}
        if desde:
            date_match["$gte"] = desde
        if hasta:
            date_match["$lte"] = hasta
        match["$or"] = [
            {"procesadaEn": date_match},
            {"solicitadaEn": date_match},
        ]
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$estado",
            "cantidad": {"$sum": 1},
            "monto": {"$sum": "$monto"},
        }},
        {"$sort": {"cantidad": -1}},
    ]
    return execute(db, redis_cli, "refunds", {"desde": desde, "hasta": hasta}, pipeline)


def fraud_attempts(db, redis_cli) -> tuple[list, str]:
    pipeline = [
        {"$match": {"resultado": {
            "$in": [
                "firma_invalida",
                "validacion_concurrente",
                "ya_usada",
                "boleta_devuelta",
                "boleta_anulada",
                "boleta_no_encontrada",
            ],
        }}},
        {"$lookup": {
            "from": "boletas",
            "localField": "boletaId",
            "foreignField": "_id",
            "as": "boleta",
        }},
        {"$set": {"boletaInfo": {"$arrayElemAt": ["$boleta", 0]}}},
        {"$lookup": {
            "from": "eventos",
            "let": {"funcionId": "$boletaInfo.funcionId"},
            "pipeline": [
                {"$match": {"$expr": {"$in": ["$$funcionId", "$funciones.funcionId"]}}},
                {"$project": {"_id": 1, "nombre": 1}},
            ],
            "as": "evento",
        }},
        {"$set": {"eventoInfo": {"$arrayElemAt": ["$evento", 0]}}},
        {"$group": {
            "_id": {
                "eventoId": "$eventoInfo._id",
                "evento": "$eventoInfo.nombre",
                "puerta": "$puerta",
                "resultado": "$resultado",
            },
            "intentos": {"$sum": 1},
        }},
        {"$sort": {"intentos": -1}},
    ]
    return execute(db, redis_cli, "fraud-attempts", {}, pipeline)


def attendance(db, redis_cli, funcion_id: str | None = None) -> tuple[list, str]:
    match: dict = {}
    if funcion_id:
        match["funcionId"] = funcion_id
    pipeline = [
        {"$match": match},
        {"$lookup": {
            "from": "validaciones",
            "let": {"boletaId": "$_id"},
            "pipeline": [
                {"$match": {"$expr": {
                    "$and": [
                        {"$eq": ["$boletaId", "$$boletaId"]},
                        {"$eq": ["$resultado", "aceptada"]},
                    ],
                }}},
            ],
            "as": "validacionesAceptadas",
        }},
        {"$facet": {
            "porFuncion": [
                {"$group": {
                    "_id": "$funcionId",
                    "vendidas": {"$sum": {"$cond": [{"$in": ["$estado", ["valida", "usada"]]}, 1, 0]}},
                    "asistentes": {"$sum": {"$cond": [{"$gt": [{"$size": "$validacionesAceptadas"}, 0]}, 1, 0]}},
                }},
                {"$project": {
                    "_id": 0,
                    "funcionId": "$_id",
                    "vendidas": 1,
                    "asistentes": 1,
                    "inasistentes": {"$subtract": ["$vendidas", "$asistentes"]},
                }},
            ],
            "porPuerta": [
                {"$unwind": "$validacionesAceptadas"},
                {"$group": {
                    "_id": {
                        "funcionId": "$funcionId",
                        "puerta": "$validacionesAceptadas.puerta",
                        "franja": {"$substrBytes": ["$validacionesAceptadas.fecha", 11, 2]},
                    },
                    "asistentes": {"$sum": 1},
                }},
                {"$project": {
                    "_id": 0,
                    "funcionId": "$_id.funcionId",
                    "puerta": "$_id.puerta",
                    "asistentes": 1,
                    "franjaHoraria": "$_id.franja",
                }},
            ],
        }},
    ]
    return execute(db, redis_cli, "attendance", {"funcionId": funcion_id}, pipeline)
