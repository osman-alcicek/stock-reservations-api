CREATE TABLE IF NOT EXISTS products (
    sku text PRIMARY KEY,
    available integer NOT NULL CHECK (available >= 0)
);

CREATE TABLE IF NOT EXISTS reservations (
    id uuid PRIMARY KEY,
    sku text NOT NULL REFERENCES products(sku),
    quantity integer NOT NULL CHECK (quantity > 0)
);
