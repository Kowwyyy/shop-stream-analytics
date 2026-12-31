CREATE DATABASE IF NOT EXISTS shop;

CREATE TABLE IF NOT EXISTS shop.products
(
    product_id UInt32,
    name String,
    category LowCardinality(String),
    price_rub UInt32
)
ENGINE = MergeTree ORDER BY product_id;

INSERT INTO shop.products VALUES
    (1, 'Мышь', 'Электроника', 1490),
    (2, 'Наушники', 'Электроника', 3990),
    (3, 'Термос', 'Туризм', 1290),
    (4, 'Рюкзак', 'Туризм', 3490),
    (5, 'Плед', 'Дом', 1890),
    (6, 'Кружка', 'Дом', 490);

CREATE TABLE IF NOT EXISTS shop.orders
(
    order_id UUID,
    created_at DateTime('Asia/Vladivostok'),
    product_id UInt32,
    category LowCardinality(String),
    city LowCardinality(String),
    price_rub UInt32,
    quantity UInt16
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(created_at)
ORDER BY (category, created_at, product_id);

CREATE TABLE IF NOT EXISTS shop.sales_minute
(
    minute DateTime('Asia/Vladivostok'),
    category LowCardinality(String),
    orders_count UInt64,
    revenue_rub UInt64
)
ENGINE = SummingMergeTree
PARTITION BY toYYYYMM(minute)
ORDER BY (minute, category);

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.sales_mv TO shop.sales_minute AS
SELECT toStartOfMinute(created_at) AS minute, category,
       count() AS orders_count, sum(price_rub * quantity) AS revenue_rub
FROM shop.orders
GROUP BY minute, category;
