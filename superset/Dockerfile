FROM apache/superset:5.0.0
USER root
RUN uv pip install --python /app/.venv/bin/python \
    clickhouse-connect==0.8.18 psycopg2-binary==2.9.10
USER superset
ENV SUPERSET_CONFIG_PATH=/opt/shop/superset_config.py
CMD ["bash", "/opt/shop/start.sh"]
