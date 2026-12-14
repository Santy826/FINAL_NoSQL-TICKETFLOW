from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from app.services import reservation_service


class FakeRedis:
    def __init__(self):
        self.values = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.values:
            return False
        self.values[key] = str(value)
        return True

    def delete(self, key):
        self.values.pop(key, None)

    def get(self, key):
        return self.values.get(key)

    def decrby(self, key, amount):
        return int(self.values.setdefault(key, 0)) - amount

    def incrby(self, key, amount):
        value = int(self.values.get(key, 0)) + amount
        self.values[key] = str(value)
        return value

    def eval(self, script, numkeys, key, seed, amount, ttl):
        if key not in self.values:
            self.values[key] = str(seed)
        remaining = int(self.values[key]) - amount
        if remaining < 0:
            return -1
        self.values[key] = str(remaining)
        return remaining


@pytest.fixture
def reservation_db():
    class Collection:
        def __init__(self):
            self.docs = []

        def find_one(self, query=None, *args, **kwargs):
            for doc in self.docs:
                matches = all(doc.get(key) == value for key, value in (query or {}).items())
                if matches:
                    return dict(doc)
            return None

        def find(self, *args, **kwargs):
            return list(self.docs)

        def insert_one(self, doc):
            self.docs.append(dict(doc))

        def find_one_and_update(self, query, update, return_document=False):
            for doc in self.docs:
                if doc.get("_id") == query.get("_id") and doc.get("estado") == query.get("estado"):
                    doc.update(update["$set"])
                    return dict(doc)
            return None

        def count_documents(self, *args, **kwargs):
            return 0

    class DB:
        def __init__(self):
            self.eventos = Collection()
            self.recintos = Collection()
            self.reservas = Collection()
            self.boletas = Collection()

    db = DB()
    db.recintos.docs = [{
        "_id": "rec_01",
        "secciones": [{
            "codigo": "NORTE",
            "tipo": "numerada",
            "filas": [{"fila": "A", "sillas": 10}],
        }, {
            "codigo": "GENERAL",
            "tipo": "general",
            "capacidad": 100,
        }],
    }]
    db.eventos.docs = [{
        "_id": "evt_01",
        "funciones": [{"funcionId": "fn_01", "recintoId": "rec_01"}],
    }]

    def find_event(query):
        if "funciones.funcionId" in query:
            return db.eventos.docs[0]
        return None

    db.eventos.find_one = find_event

    def find_venue(query):
        venue_id = query.get("_id") if isinstance(query, dict) else query
        return db.recintos.docs[0] if db.recintos.docs[0]["_id"] == venue_id else None

    db.recintos.find_one = find_venue
    return db


def test_reserva_numerada_exitosa_y_cancelacion(reservation_db):
    redis_cli = FakeRedis()
    reservation = reservation_service.create(
        reservation_db,
        redis_cli,
        "usr_01",
        "fn_01",
        [{"seccion": "NORTE", "silla": "NORTE-A-1", "cantidad": 1}],
    )

    assert reservation["estado"] == "activa"
    assert redis_cli.get("lock:silla:fn_01:NORTE-A-1") == reservation["_id"]

    cancelled = reservation_service.cancel(
        reservation_db, redis_cli, reservation["_id"], "usr_01"
    )
    assert cancelled["estado"] == "cancelada"
    assert redis_cli.get("lock:silla:fn_01:NORTE-A-1") is None


def test_reserva_misma_silla_rechazada(reservation_db):
    redis_cli = FakeRedis()
    items = [{"seccion": "NORTE", "silla": "NORTE-A-1", "cantidad": 1}]
    reservation_service.create(reservation_db, redis_cli, "usr_01", "fn_01", items)

    with pytest.raises(HTTPException) as error:
        reservation_service.create(reservation_db, redis_cli, "usr_02", "fn_01", items)

    assert error.value.status_code == 409


def test_concurrencia_misma_silla_solo_un_exito(reservation_db):
    redis_cli = FakeRedis()
    items = [{"seccion": "NORTE", "silla": "NORTE-A-2", "cantidad": 1}]

    def reserve(index):
        try:
            reservation_service.create(
                reservation_db, redis_cli, f"usr_{index}", "fn_01", items
            )
            return 201
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(reserve, range(20)))

    assert results.count(201) == 1
    assert results.count(409) == 19


def test_disponibilidad_incluye_bloqueo_redis_y_cupo_general(reservation_db):
    redis_cli = FakeRedis()
    redis_cli.set("lock:silla:fn_01:NORTE-A-3", "res_external", nx=True)
    redis_cli.set("cupo:fn_01:GENERAL", 91)

    data = reservation_service.availability(reservation_db, "fn_01", redis_cli)

    norte = next(section for section in data["secciones"] if section["seccion"] == "NORTE")
    locked = next(seat for seat in norte["sillas"] if seat["silla"] == "NORTE-A-3")
    general = next(section for section in data["secciones"] if section["seccion"] == "GENERAL")

    assert locked["estado"] == "reservada"
    assert general["disponibles"] == 91


def test_reserva_expirada_no_puede_cancelarse(reservation_db):
    redis_cli = FakeRedis()
    reservation = reservation_service.create(
        reservation_db,
        redis_cli,
        "usr_01",
        "fn_01",
        [{"seccion": "NORTE", "silla": "NORTE-A-4", "cantidad": 1}],
    )
    for doc in reservation_db.reservas.docs:
        if doc["_id"] == reservation["_id"]:
            doc["expiraEn"] = "2000-01-01T00:00:00+00:00"

    with pytest.raises(HTTPException) as error:
        reservation_service.cancel(
            reservation_db, redis_cli, reservation["_id"], "usr_01"
        )

    assert error.value.status_code == 409
    assert reservation_db.reservas.find_one({"_id": reservation["_id"]})["estado"] == "expirada"


def test_zona_general_atomica_y_silla_invalida(reservation_db):
    redis_cli = FakeRedis()
    general = reservation_service.create(
        reservation_db,
        redis_cli,
        "usr_01",
        "fn_01",
        [{"seccion": "GENERAL", "cantidad": 3}],
    )
    assert general["estado"] == "activa"
    assert redis_cli.get("cupo:fn_01:GENERAL") == "97"

    with pytest.raises(HTTPException) as error:
        reservation_service.create(
            reservation_db,
            redis_cli,
            "usr_02",
            "fn_01",
            [{"seccion": "NORTE", "silla": "NORTE-A-999", "cantidad": 1}],
        )
    assert error.value.status_code == 422


class ListingCollection:
    """Colección mínima: guarda el último pipeline y filtra find() por igualdad."""

    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self.last_pipeline = None
        self.updated = []

    def find(self, query=None, projection=None):
        def ok(doc, key, value):
            if isinstance(value, dict) and "$lte" in value:
                return doc.get(key) <= value["$lte"]
            if isinstance(value, dict) and "$in" in value:
                return doc.get(key) in value["$in"]
            return doc.get(key) == value
        return [dict(d) for d in self.docs if all(ok(d, k, v) for k, v in (query or {}).items())]

    def find_one_and_update(self, query, update, return_document=False):
        for doc in self.docs:
            if doc["_id"] == query["_id"] and doc["estado"] == query["estado"]:
                doc.update(update["$set"])
                self.updated.append(doc["_id"])
                return dict(doc)
        return None

    def aggregate(self, pipeline):
        self.last_pipeline = pipeline
        return iter([])


class ListingDB:
    def __init__(self, reservas=None, eventos=None):
        self.reservas = ListingCollection(reservas)
        self.eventos = ListingCollection(eventos)


def _match(db):
    return db.reservas.last_pipeline[0]["$match"]


def test_listar_mis_reservas_filtra_por_usuario_y_estado():
    db = ListingDB()
    reservation_service.list_reservations(db, FakeRedis(), {"_id": "usr_01", "rol": "comprador"}, estado="pagada")

    assert _match(db) == {"usuarioId": "usr_01", "estado": "pagada"}
    lookup = next(stage["$lookup"] for stage in db.reservas.last_pipeline if "$lookup" in stage)
    assert lookup["from"] == "eventos"


def test_listar_todas_requiere_rol_de_gestion():
    with pytest.raises(HTTPException) as error:
        reservation_service.list_reservations(
            ListingDB(), FakeRedis(), {"_id": "usr_01", "rol": "comprador"}, alcance="todas",
        )
    assert error.value.status_code == 403


def test_administrador_ve_todas_y_organizador_solo_sus_funciones():
    db = ListingDB()
    reservation_service.list_reservations(db, FakeRedis(), {"_id": "adm", "rol": "administrador"}, alcance="todas")
    assert _match(db) == {}

    db = ListingDB(eventos=[
        {"_id": "evt_1", "organizadorId": "org_1", "funciones": [{"funcionId": "fn_1"}, {"funcionId": "fn_2"}]},
        {"_id": "evt_2", "organizadorId": "org_2", "funciones": [{"funcionId": "fn_9"}]},
    ])
    org = {"_id": "usr_org", "rol": "organizador", "organizadorId": "org_1"}
    reservation_service.list_reservations(db, FakeRedis(), org, alcance="todas")
    assert _match(db) == {"funcionId": {"$in": ["fn_1", "fn_2"]}}

    assert reservation_service.list_reservations(db, FakeRedis(), org, alcance="todas", funcion_id="fn_9") == []


def test_listar_marca_como_expiradas_las_reservas_vencidas():
    redis_cli = FakeRedis()
    db = ListingDB(reservas=[
        {"_id": "res_vencida", "usuarioId": "usr_01", "funcionId": "fn_01", "estado": "activa",
         "expiraEn": "2000-01-01T00:00:00+00:00", "items": [{"seccion": "NORTE", "silla": "NORTE-A-5"}]},
        {"_id": "res_vigente", "usuarioId": "usr_01", "funcionId": "fn_01", "estado": "activa",
         "expiraEn": "2999-01-01T00:00:00+00:00", "items": []},
    ])
    redis_cli.set("lock:silla:fn_01:NORTE-A-5", "res_vencida")

    reservation_service.list_reservations(db, redis_cli, {"_id": "usr_01", "rol": "comprador"})

    assert db.reservas.updated == ["res_vencida"]
    assert redis_cli.get("lock:silla:fn_01:NORTE-A-5") is None


def test_estado_invalido_es_rechazado():
    with pytest.raises(HTTPException) as error:
        reservation_service.list_reservations(ListingDB(), FakeRedis(), {"_id": "u", "rol": "comprador"}, estado="rara")
    assert error.value.status_code == 422
