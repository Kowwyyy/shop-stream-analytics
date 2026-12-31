import os
from urllib.parse import quote

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
password = quote(os.environ["POSTGRES_PASSWORD"], safe="")
SQLALCHEMY_DATABASE_URI = f"postgresql+psycopg2://superset:{password}@postgres/superset"

CACHE_CONFIG = {
    "CACHE_TYPE": "RedisCache",
    "CACHE_REDIS_URL": "redis://redis:6379/0",
    "CACHE_KEY_PREFIX": "shop_",
    "CACHE_DEFAULT_TIMEOUT": 30,
}
DATA_CACHE_CONFIG = {**CACHE_CONFIG, "CACHE_KEY_PREFIX": "sales_", "CACHE_DEFAULT_TIMEOUT": 10}
WTF_CSRF_TIME_LIMIT = None
TALISMAN_ENABLED = False
