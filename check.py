import os
from pathlib import Path

from generator.main import query

for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
    if line.strip() and not line.startswith("#"):
        key, value = line.split("=", 1)
        os.environ.setdefault(key, value)
os.environ.setdefault("CH_URL", f"http://127.0.0.1:{os.environ['CH_PORT']}/")

result = query("""
SELECT count(), uniqExact(order_id), sum(price_rub * quantity),
       countIf(product_id NOT IN (SELECT product_id FROM shop.products)),
       (SELECT sum(orders_count) FROM shop.sales_minute),
       (SELECT sum(revenue_rub) FROM shop.sales_minute)
FROM shop.orders
""", retry=False)
total, unique, revenue, missing, aggregated, sales = map(int, result.split())
print(f"Заказы {total} / {aggregated}, выручка {revenue} / {sales}, без товара {missing}")
if not (total > 0 and total == unique == aggregated and revenue == sales and missing == 0):
    raise SystemExit("Проверь данные и останови генератор перед сверкой")

history = query("""
WITH (SELECT min(end_minute) FROM shop.history_window) AS boundary
SELECT uniqExact(toStartOfMinute(created_at)), count(), countIf(quantity >= 30)
FROM shop.orders
WHERE created_at >= (boundary - 2880) * 60 AND created_at < boundary * 60
""", retry=False)
minutes, orders, anomalies = map(int, history.split())
print(f"История: {minutes}/2880 минут, {orders} заказов, крупных заказов {anomalies}")
if minutes != 2880:
    raise SystemExit("В истории есть пропуски")
