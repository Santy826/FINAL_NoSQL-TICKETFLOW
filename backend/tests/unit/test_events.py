import pytest
from app.api.dependencies import get_current_user
from app.main import app


@pytest.fixture
def org_user():
    return {
        "_id": "usr_organizador_01",
        "nombre": "Organizador User",
        "correo": "org@ticketflow.com",
        "rol": "organizador",
    }


def test_crear_evento_con_funciones_ok(client, mock_db, org_user):
    app.dependency_overrides[get_current_user] = lambda: org_user

    mock_db.organizadores.find_one.return_value = {"_id": "org_01"}
    mock_db.recintos.find_one.return_value = {
        "_id": "rec_01",
        "secciones": [{"codigo": "PLATEA"}, {"codigo": "GENERAL"}],
    }
    mock_db.eventos.insert_one.return_value = None

    payload = {
        "nombre": "Festival Estéreo Picnic 2027",
        "categoria": "festival",
        "organizadorId": "org_01",
        "restriccionEdad": 18,
        "atributos": {"generos": ["indie", "rock"], "dias": 3},
        "funciones": [
            {
                "fechaHora": "2027-03-20T14:00:00-05:00",
                "recintoId": "rec_01",
                "ciudad": "Bogotá",
                "estado": "abierta",
                "precios": {"PLATEA": 450000, "GENERAL": 280000},
            }
        ],
    }

    response = client.post("/api/v1/events", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["nombre"] == "Festival Estéreo Picnic 2027"
    assert data["estado"] == "borrador"
    assert len(data["funciones"]) == 1
    assert "funcionId" in data["funciones"][0]


def test_crear_evento_organizador_no_existe_error(client, mock_db, org_user):
    app.dependency_overrides[get_current_user] = lambda: org_user
    mock_db.organizadores.find_one.return_value = None

    payload = {
        "nombre": "Evento Fantasma",
        "categoria": "musica",
        "organizadorId": "org_inexistente",
    }

    response = client.post("/api/v1/events", json=payload)
    assert response.status_code == 404


def test_crear_evento_seccion_invalida_error(client, mock_db, org_user):
    app.dependency_overrides[get_current_user] = lambda: org_user

    mock_db.organizadores.find_one.return_value = {"_id": "org_01"}
    mock_db.recintos.find_one.return_value = {
        "_id": "rec_01",
        "secciones": [{"codigo": "GENERAL"}],
    }

    payload = {
        "nombre": "Concierto",
        "categoria": "musica",
        "organizadorId": "org_01",
        "funciones": [
            {
                "fechaHora": "2027-04-10T20:00:00-05:00",
                "recintoId": "rec_01",
                "ciudad": "Cali",
                "precios": {
                    "GENERAL": 50000,
                    "VIP_INEXISTENTE": 120000,
                },
            }
        ],
    }

    response = client.post("/api/v1/events", json=payload)
    assert response.status_code == 422


def test_crear_evento_ciudad_distinta_recinto_error(client, mock_db, org_user):
    app.dependency_overrides[get_current_user] = lambda: org_user

    mock_db.organizadores.find_one.return_value = {"_id": "org_01"}
    mock_db.recintos.find_one.return_value = {
        "_id": "rec_01",
        "ciudad": "Cali",
        "secciones": [{"codigo": "GENERAL"}],
    }

    payload = {
        "nombre": "Concierto",
        "categoria": "musica",
        "organizadorId": "org_01",
        "funciones": [{
            "fechaHora": "2027-04-10T20:00:00-05:00",
            "recintoId": "rec_01",
            "ciudad": "Bogotá",
            "precios": {"GENERAL": 50000},
        }],
    }

    response = client.post("/api/v1/events", json=payload)
    assert response.status_code == 422


def test_listar_publicados_no_omite_evento_sin_recinto(client, mock_db):
    mock_db.eventos.find.return_value = [
        {
            "_id": "evt_publicado",
            "nombre": "Evento publicado",
            "estado": "publicado",
            "funciones": [{
                "funcionId": "fn_1",
                "recintoId": "rec_inexistente",
                "fechaHora": "2027-06-01T20:00:00-05:00",
            }],
        },
    ]
    mock_db.recintos.find_one.return_value = None

    response = client.get("/api/v1/events?estado=publicado")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["nombre"] == "Evento publicado"


def test_crear_evento_edad_negativa_error(client, org_user):
    app.dependency_overrides[get_current_user] = lambda: org_user

    payload = {
        "nombre": "Evento Invalido",
        "categoria": "teatro",
        "organizadorId": "org_01",
        "restriccionEdad": -5,
    }

    response = client.post("/api/v1/events", json=payload)
    assert response.status_code == 422


def test_cancelar_evento_ok(client, mock_db, org_user):
    app.dependency_overrides[get_current_user] = lambda: org_user
    mock_db.eventos.find_one_and_update.return_value = {
        "_id": "evt_001",
        "nombre": "Evento a cancelar",
        "estado": "cancelado",
    }

    response = client.patch("/api/v1/events/evt_001/cancel")
    assert response.status_code == 200
    assert response.json()["estado"] == "cancelado"


class DictRedis:
    """Redis mínimo en memoria para probar caché e invalidación."""

    def __init__(self):
        self.values = {}
        self.ttls = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, ex=None, **kwargs):
        self.values[key] = value
        self.ttls[key] = ex
        return True

    def scan_iter(self, match=None):
        prefix = (match or "*").rstrip("*")
        return iter([key for key in list(self.values) if key.startswith(prefix)])

    def delete(self, *keys):
        for key in keys:
            self.values.pop(key, None)

    def eval(self, *args, **kwargs):
        return 1


@pytest.fixture
def cache_redis():
    from app.api.dependencies import _get_optional_redis

    redis = DictRedis()
    app.dependency_overrides[_get_optional_redis] = lambda: redis
    return redis


def test_listar_eventos_usa_cache_redis_con_ttl(client, mock_db, cache_redis):
    mock_db.eventos.find.return_value = [{"_id": "evt_1", "nombre": "Rock", "estado": "publicado"}]

    first = client.get("/api/v1/events?estado=publicado")
    second = client.get("/api/v1/events?estado=publicado")

    assert first.headers["X-Cache"] == "miss"
    assert second.headers["X-Cache"] == "hit"
    assert first.json() == second.json() == [{"_id": "evt_1", "nombre": "Rock", "estado": "publicado"}]
    assert mock_db.eventos.find.call_count == 1
    assert cache_redis.ttls == {"event:list:estado=publicado": 300}


def test_detalle_evento_usa_cache_y_no_memoriza_404(client, mock_db, cache_redis):
    mock_db.eventos.find_one.return_value = None
    assert client.get("/api/v1/events/evt_x").status_code == 404
    assert cache_redis.values == {}

    mock_db.eventos.find_one.return_value = {"_id": "evt_1", "nombre": "Rock"}
    first = client.get("/api/v1/events/evt_1")
    second = client.get("/api/v1/events/evt_1")

    assert first.headers["X-Cache"] == "miss"
    assert second.headers["X-Cache"] == "hit"
    assert second.json()["nombre"] == "Rock"
    assert cache_redis.ttls["event:detail:evt_1"] == 300


@pytest.mark.parametrize("method,path,body", [
    ("patch", "/api/v1/events/evt_1", {"nombre": "Nuevo nombre"}),
    ("patch", "/api/v1/events/evt_1/cancel", None),
    ("patch", "/api/v1/events/evt_1/publish", None),
])
def test_cambios_de_evento_invalidan_cache(client, mock_db, org_user, cache_redis, method, path, body):
    app.dependency_overrides[get_current_user] = lambda: org_user
    cache_redis.set("event:list:", "[]", ex=300)
    cache_redis.set("event:detail:evt_1", "{}", ex=300)
    cache_redis.set("report:occupancy:", "[]", ex=300)
    mock_db.eventos.find_one_and_update.return_value = {"_id": "evt_1", "nombre": "x", "estado": "publicado"}

    response = getattr(client, method)(path, json=body)

    assert response.status_code == 200
    assert cache_redis.values == {}


def test_crear_evento_invalida_cache(client, mock_db, org_user, cache_redis):
    app.dependency_overrides[get_current_user] = lambda: org_user
    cache_redis.set("event:list:", "[]", ex=300)
    mock_db.organizadores.find_one.return_value = {"_id": "org_01"}

    response = client.post("/api/v1/events", json={
        "nombre": "Nuevo", "categoria": "teatro", "organizadorId": "org_01",
    })

    assert response.status_code == 201
    assert cache_redis.values == {}


def test_venta_invalida_cache_de_eventos_y_reportes():
    from app.services import report_service

    redis = DictRedis()
    redis.set("event:list:", "[]", ex=300)
    redis.set("event:detail:evt_1", "{}", ex=300)
    redis.set("report:sales:", "[]", ex=300)
    redis.set("sesion:abc", "usuario", ex=1800)

    removed = report_service.invalidate(None, redis)

    assert removed == 3
    assert list(redis.values) == ["sesion:abc"]
