import json
import logging
import math
import os
import random
import signal
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

stop = threading.Event()
local_time = timezone(timedelta(hours=10))
cities = ["Владивосток", "Артём", "Уссурийск", "Находка"]


def query(sql, body=b"", *, retry=True):
    data = sql.encode() + b"\n" + body
    headers = {
        "X-ClickHouse-User": os.environ["CLICKHOUSE_USER"],
        "X-ClickHouse-Key": os.environ["CLICKHOUSE_PASSWORD"],
    }
    request = Request(os.environ["CH_URL"], data, headers)
    delay = 1
    while not stop.is_set():
        try:
            with urlopen(request, timeout=8) as response:
                return response.read()
        except HTTPError as error:
            if not retry or error.code < 500:
                raise
            logging.warning("%s", error.read()[:300])
        except OSError as error:
            if not retry:
                raise
            logging.warning("%s", error)
        stop.wait(delay)
        delay = min(delay * 2, 30)
    raise SystemExit


def batch(products, now, size, rng):
    hour = datetime.fromtimestamp(now, local_time).hour
    factor = 0.2 if hour < 8 else 1.5 if 18 <= hour < 23 else 1
    for _ in range(max(2, round(size * factor * rng.uniform(0.85, 1.15)))):
        product = rng.choice(products)
        quantity = rng.choice([1, 1, 1, 2, 3])
        if rng.random() < 0.002:
            quantity = rng.randint(30, 60)
        yield dict(product, order_id=str(uuid.uuid4()), created_at=now,
                   city=rng.choices(cities, weights=[5, 1, 2, 2])[0], quantity=quantity)


def insert(orders, *, retry=True):
    body = "\n".join(map(json.dumps, orders)).encode()
    query("INSERT INTO shop.orders FORMAT JSONEachRow", body, retry=retry)


def load_history(products, size, interval, seed):
    # Фиксируем границы один раз, даже если генератор перезапустят завтра.
    query("CREATE TABLE IF NOT EXISTS shop.history_window "
          "(end_minute UInt32) ENGINE = MergeTree ORDER BY end_minute")
    query("INSERT INTO shop.history_window SELECT intDiv(toUnixTimestamp(now()), 60) "
          "WHERE NOT EXISTS (SELECT 1 FROM shop.history_window)")
    end = int(query("SELECT min(end_minute) FROM shop.history_window"))
    start = end - 48 * 60
    sql = f"""
        SELECT DISTINCT intDiv(toUnixTimestamp(minute), 60)
        FROM shop.sales_minute WHERE minute >= {start * 60} AND minute < {end * 60}
    """
    existing = set(map(int, query(sql).split()))
    missing = sorted(set(range(start, end)) - existing)
    logging.info("История: осталось минут %d", len(missing))
    for offset in range(0, len(missing), 15):
        orders = []
        for minute in missing[offset:offset + 15]:
            if stop.is_set():
                raise SystemExit
            rng = random.Random(f"{seed}:{minute}")
            first = math.ceil((minute - start) * 60 / interval)
            last = math.ceil((minute - start + 1) * 60 / interval)
            for tick in range(first, last):
                timestamp = start * 60 + int(tick * interval)
                orders.extend(batch(products, timestamp, size, rng))
        if orders:
            # После обрыва проверяем записанные минуты заново через перезапуск.
            insert(orders, retry=False)
    logging.info("История готова")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    seed = int(os.environ["SEED"])
    rng = random.Random(seed)
    size = int(os.environ["BATCH_SIZE"])
    interval = float(os.environ["INTERVAL"])
    if size < 2 or not 0 < interval < float("inf"):
        raise ValueError("BATCH_SIZE >= 2, INTERVAL > 0")

    rows = query("SELECT product_id, category, price_rub FROM shop.products "
                 "ORDER BY product_id FORMAT JSONEachRow")
    products = [json.loads(row) for row in rows.splitlines()]
    load_history(products, size, interval, seed)
    while not stop.is_set():
        orders = list(batch(products, int(time.time()), size, rng))
        insert(orders)
        logging.info("Записано заказов: %d", len(orders))
        stop.wait(interval)


if __name__ == "__main__":
    main()
