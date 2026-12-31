import json
import os
from urllib.parse import quote

from superset.app import create_app

app = create_app()


def metric(name, column):
    return {
        "expressionType": "SQL",
        "sqlExpression": f"SUM({column})",
        "label": name,
        "hasCustomLabel": True,
    }


def layout(charts):
    root, grid = "ROOT_ID", "GRID_ID"
    nodes = {
        "DASHBOARD_VERSION_KEY": "v2",
        root: {"id": root, "type": "ROOT", "children": [grid]},
        grid: {"id": grid, "type": "GRID", "children": [], "parents": [root]},
    }
    for i, widths in enumerate(((4, 8), (5, 7))):
        row = f"ROW-sales{i}"
        nodes[grid]["children"].append(row)
        nodes[row] = {
            "id": row, "type": "ROW", "parents": [root, grid],
            "children": [], "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
        for j, width in enumerate(widths):
            chart = charts[i * 2 + j]
            key = f"CHART-{chart.id}"
            nodes[row]["children"].append(key)
            nodes[key] = {
                "id": key, "type": "CHART", "children": [], "parents": [root, grid, row],
                "meta": {"chartId": chart.id, "sliceName": chart.slice_name,
                         "width": width, "height": 34 if i == 0 else 38},
            }
    return nodes


def setup():
    from superset import db, security_manager
    from superset.connectors.sqla.models import SqlaTable
    from superset.models.core import Database
    from superset.models.dashboard import Dashboard
    from superset.models.slice import Slice

    session = db.session
    login = os.environ["SUPERSET_ADMIN"]
    admin = security_manager.find_user(username=login)
    if not admin:
        admin = security_manager.add_user(
            login, "Shop", "Admin", "admin@shop.local",
            security_manager.find_role("Admin"), os.environ["SUPERSET_PASSWORD"],
        )
    if not admin:
        raise RuntimeError("Не удалось создать администратора")

    database = session.query(Database).filter_by(database_name="Shop ClickHouse").one_or_none()
    if not database:
        database = Database(database_name="Shop ClickHouse", expose_in_sqllab=True)
        session.add(database)
    user = quote(os.environ["CLICKHOUSE_USER"], safe="")
    password = quote(os.environ["CLICKHOUSE_PASSWORD"], safe="")
    database.set_sqlalchemy_uri(f"clickhousedb://{user}:{password}@clickhouse:8123/shop")
    session.flush()
    if session.query(Dashboard).filter_by(slug="shop-sales").first():
        session.commit()
        return

    def dataset(name, sql):
        table = session.query(SqlaTable).filter_by(
            database_id=database.id, schema="shop", table_name=name
        ).one_or_none()
        if not table:
            table = SqlaTable(database=database, schema="shop", table_name=name,
                              sql=sql, owners=[admin])
            session.add(table)
            session.flush()
            table.fetch_metadata()
        return table

    totals = dataset("sales_15min", """
        SELECT toStartOfInterval(minute, INTERVAL 15 MINUTE) AS period,
               category, sum(orders_count) AS orders, sum(revenue_rub) AS revenue
        FROM shop.sales_minute GROUP BY period, category
    """)
    goods = dataset("sales_by_product", """
        SELECT p.name AS product, o.category AS category,
               sum(o.price_rub * o.quantity) AS revenue, count() AS orders
        FROM shop.orders AS o INNER JOIN shop.products AS p ON o.product_id = p.product_id
        GROUP BY p.name, o.category
    """)
    charts = []

    def chart(title, kind, source=totals, row_limit=10000, **options):
        params = dict(datasource=f"{source.id}__table", viz_type=kind,
                      time_range="No filter", adhoc_filters=[], row_limit=row_limit,
                      color_scheme="supersetColors", **options)
        item = Slice(slice_name=title, viz_type=kind, datasource_type="table",
                     datasource_id=source.id, owners=[admin], params=json.dumps(params))
        session.add(item)
        session.flush()
        params["slice_id"] = item.id
        item.params = json.dumps(params)
        charts.append(item)

    revenue = metric("Выручка, ₽", "revenue")
    orders = metric("Заказы", "orders")
    chart("Выручка за весь период, ₽", "big_number_total", metric=revenue,
          y_axis_format=",.0f", subheader="Все заказы")
    chart("Заказы по 15 минут", "echarts_timeseries_line",
          x_axis="period", granularity_sqla="period", metrics=[orders],
          groupby=[], show_legend=False, x_axis_time_format="%d.%m %H:%M",
          y_axis_format=",.0f", rich_tooltip=True)
    chart("Выручка по категориям, ₽", "echarts_timeseries_bar",
          x_axis="category", metrics=[revenue], groupby=[], show_legend=False,
          x_axis_sort="sum", x_axis_sort_asc=False, y_axis_format=".3s", show_value=True)
    chart("Топ-5 товаров по выручке", "table", goods, groupby=["product"],
          metrics=[revenue, orders], order_by_cols=[], order_desc=True,
          timeseries_limit_metric=revenue, query_mode="aggregate", page_length=5, row_limit=5,
          show_cell_bars=True, column_config={"product": {"customColumnName": "Товар"}})

    settings = {
        "refresh_frequency": 30,
        "timed_refresh_immune_slices": [],
        "native_filter_configuration": [{
            "id": "NATIVE_FILTER-category", "name": "Категория",
            "filterType": "filter_select", "type": "NATIVE_FILTER",
            "targets": [{"datasetId": totals.id, "column": {"name": "category"}}],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "controlValues": {"multiSelect": True, "enableEmptyFilter": False,
                              "inverseSelection": False, "searchAllOptions": False},
            "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
            "cascadeParentIds": [], "description": "",
        }],
    }
    session.add(Dashboard(
        dashboard_title="Продажи интернет-магазина", slug="shop-sales",
        slices=charts, owners=[admin], published=True,
        position_json=json.dumps(layout(charts)), json_metadata=json.dumps(settings),
    ))
    session.commit()


with app.app_context():
    setup()
