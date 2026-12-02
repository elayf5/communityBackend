-- Communitea database schema (PostgreSQL 13+).
-- Mirrors app/models.py. For local dev you can skip this file: `python -m app.seed` creates the
-- same tables. Use this file to review the schema or apply it manually (e.g. on RDS).

CREATE TABLE users (
    id                 UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    cognito_sub        VARCHAR(128) NOT NULL UNIQUE,
    email              VARCHAR(320) NOT NULL,
    full_name          VARCHAR(200) NOT NULL DEFAULT '',
    avatar_url         VARCHAR(1000),
    role               VARCHAR(20)  NOT NULL DEFAULT 'customer'
                       CHECK (role IN ('admin', 'customer')),
    preferred_language VARCHAR(2)   NOT NULL DEFAULT 'en'
                       CHECK (preferred_language IN ('en', 'he')),
    preferred_origin   VARCHAR(20)
                       CHECK (preferred_origin IN ('India', 'China', 'Vietnam', 'Europe')),
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT (now())
);
CREATE INDEX ix_users_email ON users (email);

CREATE TABLE categories (
    id      UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    slug    VARCHAR(60)  NOT NULL UNIQUE,
    name_en VARCHAR(100) NOT NULL,
    name_he VARCHAR(100) NOT NULL DEFAULT ''
);

CREATE TABLE products (
    id               UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    category_id      UUID NOT NULL REFERENCES categories (id) ON DELETE RESTRICT,
    origin_country   VARCHAR(20) NOT NULL
                     CHECK (origin_country IN ('India', 'China', 'Vietnam', 'Europe')),
    region           VARCHAR(100) NOT NULL DEFAULT '',
    type             VARCHAR(20) NOT NULL
                     CHECK (type IN ('black', 'green', 'oolong', 'pu-erh', 'white', 'herbal',
                                     'blend', 'coffee-beans', 'ground-coffee')),
    name_en          VARCHAR(200) NOT NULL,
    name_he          VARCHAR(200) NOT NULL DEFAULT '',
    description_en   TEXT NOT NULL DEFAULT '',
    description_he   TEXT NOT NULL DEFAULT '',
    tasting_notes_en TEXT NOT NULL DEFAULT '',
    tasting_notes_he TEXT NOT NULL DEFAULT '',
    brewing_guide_en TEXT NOT NULL DEFAULT '',
    brewing_guide_he TEXT NOT NULL DEFAULT '',
    caffeine_level   VARCHAR(20) NOT NULL DEFAULT 'medium'
                     CHECK (caffeine_level IN ('none', 'low', 'medium', 'high')),
    price            NUMERIC(10, 2) NOT NULL CONSTRAINT ck_products_price CHECK (price >= 0),
    size_label       VARCHAR(20) NOT NULL DEFAULT '',
    stock_quantity   INTEGER NOT NULL DEFAULT 0 CONSTRAINT ck_products_stock CHECK (stock_quantity >= 0),
    image_url        VARCHAR(1000),
    is_available     BOOLEAN NOT NULL DEFAULT TRUE,
    is_featured      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT (now()),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT (now())
);
CREATE INDEX ix_products_category_id    ON products (category_id);
CREATE INDEX ix_products_origin_country ON products (origin_country);

CREATE TABLE favorites (
    user_id    UUID NOT NULL REFERENCES users (id)    ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT (now()),
    PRIMARY KEY (user_id, product_id)
);

CREATE TABLE orders (
    id               UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    user_id          UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    status           VARCHAR(20) NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'confirmed', 'preparing', 'shipped',
                                       'delivered', 'cancelled')),
    total            NUMERIC(10, 2) NOT NULL,
    delivery_name    VARCHAR(200) NOT NULL,
    phone            VARCHAR(40)  NOT NULL,
    delivery_address VARCHAR(500) NOT NULL,
    notes            VARCHAR(1000) NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT (now()),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT (now())
);
CREATE INDEX ix_orders_user_id    ON orders (user_id);
CREATE INDEX ix_orders_status     ON orders (status);
CREATE INDEX ix_orders_created_at ON orders (created_at);

CREATE TABLE order_items (
    id              UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    order_id        UUID NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    -- NULL after the product is deleted; the name/price snapshot below keeps history readable.
    product_id      UUID REFERENCES products (id) ON DELETE SET NULL,
    product_name_en VARCHAR(200) NOT NULL,
    product_name_he VARCHAR(200) NOT NULL DEFAULT '',
    quantity        INTEGER NOT NULL CONSTRAINT ck_order_items_quantity CHECK (quantity > 0),
    unit_price      NUMERIC(10, 2) NOT NULL
);
CREATE INDEX ix_order_items_order_id ON order_items (order_id);
