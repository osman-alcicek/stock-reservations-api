from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from main import app, connect


def test_documentation(api):
    client, _ = api
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths["/reservations/{reservation_id}"]) == {"get", "delete"}


@pytest.fixture
def api():
    sku = uuid4().hex.upper()
    with TestClient(app) as client:
        product = f"/products/{sku}"
        response = client.post("/products", json={"sku": sku, "available": 5})
        assert response.status_code == 201
        try:
            yield client, product
        finally:
            with connect() as db:
                db.execute("DELETE FROM reservations WHERE sku = %s", (sku,))
                db.execute("DELETE FROM products WHERE sku = %s", (sku,))


def test_round_trip(api):
    client, path = api
    saved = client.post(path + "/reservations", json={"quantity": 3})
    assert saved.status_code == 201
    url = "/reservations/" + saved.json()["id"]
    assert client.get(url).json() == saved.json()
    assert client.get(path).json()["available"] == 2
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(path).json()["available"] == 5


@pytest.mark.parametrize("qty", [0, -1, 1.5, True, "2", 2**31])
def test_invalid_quantity(api, qty):
    client, path = api
    assert client.post(path + "/reservations", json={"quantity": qty}).status_code == 422
    assert client.get(path).json()["available"] == 5


def test_duplicate_and_missing(api):
    client, path = api
    assert client.post("/products", json=client.get(path).json()).status_code == 409
    missing = "/products/" + uuid4().hex.upper()
    assert client.get(missing).status_code == 404
    assert client.post(missing + "/reservations", json={"quantity": 1}).status_code == 404


def race(n, operation):
    start = Barrier(n, timeout=10)

    def run(_):
        start.wait()
        return operation()

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(run, range(n)))


def test_competing_orders(api):
    client, path = api
    replies = race(10, lambda: client.post(path + "/reservations", json={"quantity": 1}))
    assert sorted(r.status_code for r in replies) == [201] * 5 + [409] * 5
    assert client.get(path).json()["available"] == 0


def test_concurrent_release(api):
    client, path = api
    saved = client.post(path + "/reservations", json={"quantity": 4})
    url = "/reservations/" + saved.json()["id"]
    replies = race(2, lambda: client.delete(url))
    assert sorted(r.status_code for r in replies) == [204, 404]
    assert client.get(path).json()["available"] == 5
