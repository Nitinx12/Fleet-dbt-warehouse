"""Integration: MySQL source insert/update/delete on a throwaway DB.

Skipped unless GEN_RUN_INTEGRATION=1 and a reachable MySQL; uses a scratch
database (fleet_it_gen_*), never shared dev data; drops it afterwards.
"""

from __future__ import annotations

import os
import uuid

import pytest

pymysql = pytest.importorskip("pymysql")

from generators.sources.mysql import customers

RUN = os.environ.get("GEN_RUN_INTEGRATION") == "1"

ROW = {
    "customer_id": "CUST99999",
    "customer_name": "Sample Logistics",
    "customer_type": "Spot",
    "credit_terms_days": 30,
    "primary_freight_type": "General",
    "account_status": "Active",
    "contract_start_date": "2024-01-01",
    "annual_revenue_potential": 1000,
    "loaded_at": "1970-01-01T00:00:00Z",
}

DDL = """
CREATE TABLE customers (
    customer_id varchar(512) NOT NULL PRIMARY KEY,
    customer_name varchar(512) NULL,
    customer_type varchar(512) NULL,
    credit_terms_days bigint NULL,
    primary_freight_type varchar(512) NULL,
    account_status varchar(512) NULL,
    contract_start_date date NULL,
    annual_revenue_potential bigint NULL,
    loaded_at varchar(512) NULL
) ENGINE=InnoDB
"""


@pytest.mark.integration
def test_mysql_customers_insert_update_delete_throwaway() -> None:
    if not RUN:
        pytest.skip(
            "set GEN_RUN_INTEGRATION=1 with reachable MySQL for throwaway-DB test"
        )
    host = os.environ.get("MYSQL_HOST", "localhost")
    port = int(os.environ.get("MYSQL_PORT", "3306"))
    user = os.environ.get("MYSQL_USER", "root")
    password = os.environ.get("MYSQL_PASSWORD", "")
    scratch = f"fleet_it_gen_{uuid.uuid4().hex[:8]}"
    admin = pymysql.connect(
        host=host, port=port, user=user, password=password, autocommit=True
    )
    try:
        with admin.cursor() as cur:
            cur.execute(f"CREATE DATABASE `{scratch}`")
    except pymysql.err.MySQLError as exc:
        pytest.skip(f"no throwaway MySQL available: {type(exc).__name__}")

    conn = pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=scratch,
        autocommit=False,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(DDL)
        conn.commit()

        ins = customers.insert(conn, ROW)
        conn.commit()
        assert ins.op == "insert" and ins.key == {"customer_id": "CUST99999"}
        assert customers.count(conn) == 1

        upd = customers.update(
            conn, "CUST99999", {"account_status": "Inactive", "credit_terms_days": 45}
        )
        conn.commit()
        assert upd.op == "update"
        assert upd.before["account_status"] == "Active"
        assert upd.after["account_status"] == "Inactive"
        assert upd.after["credit_terms_days"] == 45

        deleted = customers.delete(conn, "CUST99999")
        conn.commit()
        assert deleted.op == "delete" and deleted.after is None
        assert customers.count(conn) == 0
    finally:
        conn.close()
        with admin.cursor() as cur:
            cur.execute(f"DROP DATABASE `{scratch}`")
        admin.close()
