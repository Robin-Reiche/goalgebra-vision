from fastapi.testclient import TestClient

from squadvector_api.main import app
from squadvector_core import PRODUCT_NAME

client = TestClient(app)


# Test-only-Routen für die Fehler-Handler, hängen nur im Testmodul an der App.
@app.get("/api/test-nur-crash")
async def _test_crash() -> None:
    raise RuntimeError("Absichtlicher Testfehler")


@app.get("/api/test-nur-validierung")
async def _test_validierung(zahl: int) -> dict[str, int]:
    return {"zahl": zahl}


def test_app_title_uses_product_name():
    assert app.title == f"{PRODUCT_NAME} API"
    assert app.title == "Goalgebra API"


def test_meta_returns_defined_state_without_snapshot():
    response = client.get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["snapshot_id"] is None
    assert body["meta"]["data_status"] == "Kein Snapshot aktiv"
    # Ohne aktiven Snapshot faellt schema_version auf die von der API
    # unterstuetzte Version zurueck (Story 10.4: 4) — es gibt keine
    # Snapshot-Version zu melden. Mit Snapshot meldet sie dessen Version (M3).
    assert body["data"]["schema_version"] == 4
    assert body["data"]["app_version"]


def test_unknown_path_returns_rfc9457_problem_json():
    response = client.get("/api/gibtesnicht")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 404
    assert body["title"] == "Nicht gefunden"
    assert body["instance"] == "/api/gibtesnicht"


def test_unhandled_exception_returns_rfc9457_problem_json():
    crash_client = TestClient(app, raise_server_exceptions=False)
    response = crash_client.get("/api/test-nur-crash")
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 500
    assert body["title"] == "Interner Serverfehler"
    assert body["instance"] == "/api/test-nur-crash"


def test_validation_error_returns_rfc9457_problem_json():
    response = client.get("/api/test-nur-validierung", params={"zahl": "keine-zahl"})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 422
    assert body["title"] == "Ungültige Anfrage"
    assert body["errors"]
