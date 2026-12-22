"""Transactional stock reservations for a single warehouse."""
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
from fastapi import FastAPI, HTTPException, Path as Param, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
    yield


app = FastAPI(title="Stock Reservations", version="1.0.0", lifespan=lifespan)
pattern = r"^[A-Z0-9][A-Z0-9_-]{0,39}$"
SKU = Annotated[str, Param(pattern=pattern)]


class Product(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(pattern=pattern)
    available: int = Field(strict=True, ge=0, le=2_147_483_647)


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(strict=True, gt=0, le=2_147_483_647)


class Reservation(RequestBody):
    id: UUID
    sku: str


@app.post("/products", status_code=201)
def create_product(product: Product) -> Product:
    with connect() as db:
        result = db.execute(
            "INSERT INTO products VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (product.sku, product.available),
        )
        if not result.rowcount:
            raise HTTPException(409, "SKU already exists")
    return product


@app.get("/products/{sku}")
def get_product(sku: SKU) -> Product:
    with connect() as db:
        row = db.execute("SELECT * FROM products WHERE sku = %s", (sku,)).fetchone()
        if row is None:
            raise HTTPException(404, "Unknown SKU")
        return Product(**row)


@app.post("/products/{sku}/reservations", status_code=201)
def reserve(sku: SKU, body: RequestBody) -> Reservation:
    with connect() as db:
        # PostgreSQL rechecks the condition after waiting for another writer.
        result = db.execute(
            """UPDATE products SET available = available - %s
               WHERE sku = %s AND available >= %s""",
            (body.quantity, sku, body.quantity),
        )
        if not result.rowcount:
            if not db.execute("SELECT 1 FROM products WHERE sku = %s", (sku,)).fetchone():
                raise HTTPException(404, "Unknown SKU")
            raise HTTPException(409, "Insufficient stock")
        item = Reservation(id=uuid4(), sku=sku, quantity=body.quantity)
        db.execute(
            "INSERT INTO reservations (id, sku, quantity) VALUES (%s, %s, %s)",
            (item.id, sku, item.quantity),
        )
        return item


@app.get("/reservations/{reservation_id}")
def get_reservation(reservation_id: UUID) -> Reservation:
    with connect() as db:
        row = db.execute(
            "SELECT * FROM reservations WHERE id = %s", (reservation_id,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Unknown reservation")
        return Reservation(**row)


@app.delete("/reservations/{reservation_id}", status_code=204)
def release(reservation_id: UUID) -> Response:
    with connect() as db:
        # Only the transaction that deletes the row can restore its quantity.
        row = db.execute(
            "DELETE FROM reservations WHERE id = %s RETURNING sku, quantity",
            (reservation_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Unknown reservation")
        db.execute(
            "UPDATE products SET available = available + %s WHERE sku = %s",
            (row["quantity"], row["sku"]),
        )
    return Response(status_code=204)
