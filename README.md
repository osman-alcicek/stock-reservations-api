# Stock Reservations API

**FastAPI · PostgreSQL · Psycopg · pytest**

Ten customers want the last five units. Who gets a reservation?
This REST API lets PostgreSQL arbitrate competing requests. In the
[concurrency test](test_api.py), five requests succeed and five receive
HTTP 409. Cancelling the same reservation twice restores stock only once.

## Run locally

With Docker Compose installed, run this in the repository directory.

```sh
docker compose up --build -d
docker compose exec api python -m pytest -q -p no:cacheprovider
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json).
Stop the containers with `docker compose down`. The named volume preserves data.

Alternatively, use Python 3.12 with a dedicated PostgreSQL 16 database.
Set `DATABASE_URL` to its connection URI, then run the following in a virtual environment.
The database role needs permission to create tables.

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python -m uvicorn main:app
```

## Try one order

In Swagger UI, select **Try it out** for each operation. Use a new SKU on repeat runs.

| Method | Path | Request body or result |
| --- | --- | --- |
| POST | /products | `{"sku":"BOLT-08","available":5}` |
| POST | /products/BOLT-08/reservations | `{"quantity":3}` → 201. Copy the returned ID. |
| GET | /products/BOLT-08 | Two units remain. |
| GET | /reservations/{id} | Returns the saved reservation. |
| DELETE | /reservations/{id} | 204. Five units are available again. |

Try reserving three more units **before** deleting the reservation. The API returns
409 and the balance stays at two. Invalid quantities return 422. Missing IDs return 404.

## Why the balance stays correct

1. A single conditional update checks availability and subtracts stock.
   A second writer waits on the same product row and rechecks the condition.
2. The reservation insert shares the same transaction. If it fails, the subtraction rolls back.
3. Cancellation uses `DELETE ... RETURNING`. Only the caller that removed the row can credit stock.

See [the routes](main.py), [database constraints](schema.sql) and [integration tests](test_api.py).
The tests use random SKUs and remove their own rows. Use a dedicated test database.

## Scope

Local learning project for one warehouse. No authentication, automatic expiration,
or idempotency keys. Retrying a successful POST can create another reservation.
Keep the API local. Compose uses example credentials and binds the API to loopback.

## Türkçe

Bu servis ürün stoğunu ayırır ve rezervasyon iptal edildiğinde stoğu geri yükler.
Stok kontrolü ve düşümü aynı SQL komutunda yapılır. Böylece eşzamanlı talepler
mevcut miktarı aşamaz. Örneği denemek için Swagger arayüzünde yukarıdaki
işlemleri sırayla çalıştırın.
