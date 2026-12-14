"""La documentación Swagger/OpenAPI debe estar completa en todos los endpoints.

Si se agrega una ruta sin resumen, descripción, esquema de respuesta o
errores documentados, estas pruebas fallan e indican cuál es.
"""
import re

import pytest

from app.main import app

SPEC = app.openapi()
OPERATIONS = [
    (f"{method.upper()} {path}", operation)
    for path, methods in SPEC["paths"].items()
    for method, operation in methods.items()
]
IDS = [name for name, _ in OPERATIONS]
ENGLISH_AUTO_SUMMARY = re.compile(r"^(Get|List|Create|Update|Delete|Register|Login|Logout|Validate|Approve|Reject|Pay|Health)\b")


def _success_responses(operation):
    return {code: value for code, value in operation["responses"].items() if code.startswith("2")}


def test_hay_endpoints_documentados():
    assert len(OPERATIONS) >= 54


@pytest.mark.parametrize("name,operation", OPERATIONS, ids=IDS)
def test_endpoint_tiene_resumen_y_descripcion_en_espanol(name, operation):
    summary = operation.get("summary", "")
    assert summary and not ENGLISH_AUTO_SUMMARY.match(summary), f"{name}: resumen ausente o autogenerado ({summary!r})"
    assert len(operation.get("description", "")) >= 30, f"{name}: falta una descripción útil"


@pytest.mark.parametrize("name,operation", OPERATIONS, ids=IDS)
def test_endpoint_tiene_esquema_de_respuesta(name, operation):
    success = _success_responses(operation)
    assert success, f"{name}: no declara respuesta exitosa"
    for code, response in success.items():
        if code == "204":
            assert "content" not in response or not response["content"], f"{name}: 204 no debe tener cuerpo"
            continue
        schema = response.get("content", {}).get("application/json", {}).get("schema")
        assert schema and schema != {}, f"{name}: la respuesta {code} no tiene esquema"
        assert response.get("description") not in (None, "", "Successful Response"), f"{name}: la respuesta {code} no tiene descripción propia"


@pytest.mark.parametrize("name,operation", OPERATIONS, ids=IDS)
def test_endpoint_documenta_sus_errores(name, operation):
    responses = operation["responses"]
    documented = {code for code in responses if code[0] in "45"}
    assert "429" in documented, f"{name}: falta el 429 del limitador de solicitudes"
    assert documented - {"422", "429"} or name == "GET /", f"{name}: no documenta sus errores reales"
    for code in documented:
        schema = responses[code].get("content", {}).get("application/json", {}).get("schema")
        assert schema, f"{name}: el error {code} no tiene esquema"
        assert responses[code].get("description"), f"{name}: el error {code} no tiene descripción"


@pytest.mark.parametrize("name,operation", OPERATIONS, ids=IDS)
def test_rutas_protegidas_documentan_401(name, operation):
    if operation.get("security"):
        assert "401" in operation["responses"], f"{name}: exige token pero no documenta 401"


def test_todos_los_tags_tienen_descripcion():
    described = {tag["name"] for tag in SPEC.get("tags", []) if tag.get("description")}
    used = {tag for _, operation in OPERATIONS for tag in operation.get("tags", [])}
    assert used <= described, f"Tags sin descripción: {sorted(used - described)}"


def test_todos_los_campos_de_los_modelos_tienen_descripcion():
    missing = [
        f"{model}.{field}"
        for model, schema in SPEC["components"]["schemas"].items()
        if model not in {"HTTPValidationError", "ValidationError"}
        for field, definition in schema.get("properties", {}).items()
        if not definition.get("description")
    ]
    assert not missing, f"Campos sin descripción: {missing}"


def test_los_modelos_de_salida_aparecen_en_swagger():
    schemas = SPEC["components"]["schemas"]
    for model in ["EventOut", "ReservationOut", "OrderOut", "TicketOut", "VenueOut", "UserOut", "TokenResponse", "ErrorResponse"]:
        assert model in schemas, f"{model} no aparece en el esquema OpenAPI"


def test_cabecera_x_cache_documentada_en_reportes_y_eventos():
    for name, operation in OPERATIONS:
        if name.startswith("GET /api/v1/reports/") or name in ("GET /api/v1/events", "GET /api/v1/events/{event_id}"):
            headers = operation["responses"]["200"].get("headers", {})
            assert "X-Cache" in headers, f"{name}: falta documentar la cabecera X-Cache"
