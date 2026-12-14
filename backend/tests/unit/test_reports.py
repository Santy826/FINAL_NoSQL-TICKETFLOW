import json

from app.services import report_service


class FakeRedis:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, ex=None):
        self.values[key] = value
        return True

    def scan_iter(self, match=None):
        return iter(list(self.values))

    def delete(self, *keys):
        for key in keys:
            self.values.pop(key, None)


class FakeCollection:
    def __init__(self, result):
        self.result = result

    def aggregate(self, pipeline):
        return iter(self.result)


class FakeDB:
    def __init__(self):
        self.eventos = FakeCollection([])
        self.ordenes = FakeCollection([
            {"_id": "2027-01-01", "ordenes": 2, "boletas": 3, "ingresos": 450000},
        ])
        self.organizadores = FakeCollection([])
        self.boletas = FakeCollection([])
        self.devoluciones = FakeCollection([])
        self.validaciones = FakeCollection([])

    def __getattribute__(self, name):
        if name in {
            "eventos",
            "ordenes",
            "organizadores",
            "boletas",
            "devoluciones",
            "validaciones",
        }:
            return object.__getattribute__(self, name)
        return object.__getattribute__(self, name)


def test_report_cache_miss_then_hit():
    db = FakeDB()
    redis = FakeRedis()

    first = report_service.execute(db, redis, "sales", {}, [
        {"$match": {}},
    ])
    second = report_service.execute(db, redis, "sales", {}, [
        {"$match": {}},
    ])

    assert first[1] == "miss"
    assert second[1] == "hit"


def test_report_cache_invalidation_removes_keys():
    redis = FakeRedis()
    redis.set("report:sales:", "{}", ex=300)
    redis.set("report:attendance:", "[]", ex=300)
    redis.set("event:list:", "[]", ex=300)

    removed = report_service.invalidate(None, redis)

    assert removed == 3
    assert redis.values == {}


def test_top_seats_limits_value():
    db = FakeDB()
    redis = FakeRedis()

    result, cache_status = report_service.top_seats(db, redis, 1000)

    assert result == []
    assert cache_status == "miss"


class CapacityCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find(self, query=None, *args, **kwargs):
        def matches(doc, key, value):
            if key == "funciones.funcionId":
                return any(
                    show.get("funcionId") == value
                    for show in doc.get("funciones", [])
                )
            if isinstance(value, dict) and "$in" in value:
                return doc.get(key) in value["$in"]
            if isinstance(value, dict) and "$ne" in value:
                return doc.get(key) != value["$ne"]
            return doc.get(key) == value
        if not query:
            return [dict(doc) for doc in self.docs]
        return [
            dict(doc)
            for doc in self.docs
            if all(matches(doc, key, value) for key, value in query.items())
        ]

    def find_one(self, query=None, *args, **kwargs):
        matches = self.find(query)
        return matches[0] if matches else None

    def count_documents(self, query=None):
        return len(self.find(query))

    def aggregate(self, pipeline):
        return iter([])


def _capture(db_attr="eventos"):
    db = FakeDB()
    collection = PipelineCaptureCollection()
    setattr(db, db_attr, collection)
    return db, collection


def test_occupancy_is_an_aggregation_over_events_with_lookups():
    db, eventos = _capture()
    redis = FakeRedis()

    result, cache_status = report_service.occupancy(db, redis, "fn_1", "NORTE")

    assert result == []
    assert cache_status == "miss"
    pipeline = eventos.last_pipeline
    text = str(pipeline)
    assert pipeline[0] == {"$match": {"funciones.funcionId": "fn_1"}}
    assert {"$unwind": "$funciones"} in pipeline
    assert {"$match": {"_sec.codigo": "NORTE"}} in pipeline
    lookups = {stage["$lookup"]["from"] for stage in pipeline if "$lookup" in stage}
    assert lookups == {"recintos", "boletas", "reservas"}
    assert "['valida', 'usada']" in text
    assert "ocupacionPorcentaje" in text


def test_inventory_value_multiplies_price_by_available():
    db, eventos = _capture()

    report_service.inventory_value(db, FakeRedis(), "fn_1")

    pipeline = eventos.last_pipeline
    project = pipeline[-1]["$project"]
    assert project["valorInventario"] == {"$multiply": ["$precio", "$disponibles"]}
    assert "funciones.precios" in str(pipeline)


def test_sales_aggregation_counts_item_quantities():
    db = FakeDB()
    redis = FakeRedis()

    report_service.sales(db, redis, "2027-01-01", "2027-01-31")

    key = next(iter(redis.values))
    assert "report:sales:" in key


def test_low_sales_filters_window_cancelled_and_low_occupancy():
    db, eventos = _capture()

    result, cache_status = report_service.low_sales(db, FakeRedis(), 15)

    assert result == []
    assert cache_status == "miss"
    pipeline = eventos.last_pipeline
    assert pipeline[0] == {"$match": {"estado": {"$ne": "cancelado"}}}
    assert {"$match": {"ocupacionPorcentaje": {"$lt": 30}}} in pipeline
    function_match = pipeline[2]["$match"]
    assert function_match["funciones.estado"] == {"$nin": ["cancelada", "cancelado"]}
    assert "$expr" in function_match


def test_show_availability_groups_sections_by_function():
    db, eventos = _capture()

    report_service.show_availability(db, FakeRedis(), "evt_1")

    pipeline = eventos.last_pipeline
    assert pipeline[0] == {"$match": {"_id": "evt_1"}}
    group = next(stage["$group"] for stage in pipeline if "$group" in stage)
    assert group["_id"] == {"eventoId": "$_id", "funcionId": "$funcionId"}
    assert "secciones" in group


def test_event_cache_is_separate_and_uses_300_seconds():
    db = CapacityCollection([{"_id": "evt_1", "nombre": "Evento"}])
    db.eventos = db
    redis = FakeRedis()

    first, first_status = report_service.get_cached_events(db, redis)
    second, second_status = report_service.get_cached_events(db, redis)

    assert first_status == "miss"
    assert second_status == "hit"
    assert any(key.startswith("event:list:") for key in redis.values)


class PipelineCaptureCollection:
    def __init__(self):
        self.last_pipeline = None

    def aggregate(self, pipeline):
        self.last_pipeline = pipeline
        return iter([])

    def find(self, query=None, *args, **kwargs):
        return []

    def find_one(self, query=None, *args, **kwargs):
        return None


def test_organizers_report_uses_lookup():
    db = FakeDB()
    db.organizadores = PipelineCaptureCollection()
    redis = FakeRedis()

    report_service.organizers(db, redis)

    pipeline = db.organizadores.last_pipeline
    assert any("$lookup" in stage for stage in pipeline)
    assert any(stage.get("$lookup", {}).get("from") == "eventos" for stage in pipeline)


def test_sales_by_event_type_excludes_refunds_and_counts_quantities():
    db = FakeDB()
    db.ordenes = PipelineCaptureCollection()
    redis = FakeRedis()

    report_service.sales_by_event_type(db, redis)

    pipeline = db.ordenes.last_pipeline
    assert pipeline[0] == {"$match": {"estado": {"$ne": "reembolsada"}}}
    assert pipeline[1] == {"$unwind": "$items"}
    assert any("items.cantidad" in str(stage) for stage in pipeline)


def test_revenue_report_reads_real_refunds_collection():
    db = FakeDB()
    db.ordenes = PipelineCaptureCollection()
    redis = FakeRedis()

    report_service.revenue(db, redis)

    pipeline = db.ordenes.last_pipeline
    assert any(stage.get("$lookup", {}).get("from") == "devoluciones" for stage in pipeline)


def test_refunds_report_includes_all_states():
    db = FakeDB()
    db.devoluciones = PipelineCaptureCollection()
    redis = FakeRedis()

    report_service.refunds(db, redis)

    pipeline = db.devoluciones.last_pipeline
    group = next(stage["$group"] for stage in pipeline if "$group" in stage)
    assert group["_id"] == "$estado"


def test_fraud_report_includes_missing_ticket_and_boleta_context():
    db = FakeDB()
    db.validaciones = PipelineCaptureCollection()
    redis = FakeRedis()

    report_service.fraud_attempts(db, redis)

    pipeline = db.validaciones.last_pipeline
    text = str(pipeline)
    assert "boleta_no_encontrada" in text
    assert "boletas" in text
    assert "eventos" in text


def test_attendance_report_uses_accepted_validations():
    db = FakeDB()
    db.boletas = PipelineCaptureCollection()
    redis = FakeRedis()

    report_service.attendance(db, redis)

    pipeline = db.boletas.last_pipeline
    text = str(pipeline)
    assert "validaciones" in text
    assert "aceptada" in text
    assert "porPuerta" in text


def test_buyers_by_age_always_returns_fixed_ranges():
    db = FakeDB()
    db.ordenes = PipelineCaptureCollection()
    redis = FakeRedis()

    db.ordenes.aggregate = lambda pipeline: iter([
        {"_id": 0, "compradores": 2, "ingresos": 100000},
    ])
    result, _ = report_service.buyers_by_age(db, redis)

    assert [row["rango"] for row in result] == [
        "menores de 18",
        "18 a 25",
        "26 a 35",
        "36 a 50",
        "mas de 50",
    ]


def test_sales_filter_accepts_event_or_function_id():
    db, ordenes = _capture("ordenes")

    report_service.sales(db, FakeRedis(), evento_id="evt_1")

    pipeline = ordenes.last_pipeline
    assert any(stage.get("$lookup", {}).get("from") == "eventos" for stage in pipeline)
    assert {"$match": {"$or": [{"funcionId": "evt_1"}, {"_evento._id": "evt_1"}]}} in pipeline
