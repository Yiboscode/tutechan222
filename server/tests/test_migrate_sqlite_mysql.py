import configparser
import hashlib
import os
import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

from server import db, migrate_sqlite


@pytest.fixture
def mysql_target(monkeypatch):
    credential_path = os.environ.get("MALL_MYSQL_MIGRATION_TEST_CNF")
    if not credential_path:
        pytest.skip("Requires an isolated MySQL server and MALL_MYSQL_MIGRATION_TEST_CNF")
    from server.mysql_db import open_connection

    config = configparser.ConfigParser(interpolation=None)
    config.read(credential_path, encoding="utf-8-sig")
    client = config["client"]
    if client["host"] != "127.0.0.1":
        pytest.fail("Migration tests require loopback MySQL")
    database = "mall_import_test_" + uuid4().hex
    common = dict(host=client["host"], port=client.getint("port"), user=client["user"], password=client["password"])
    with closing(open_connection(common)) as administrator:
        administrator.execute(f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
        try:
            for key, value in {**common, "database": database}.items():
                monkeypatch.setenv(f"MALL_MYSQL_{key.upper()}", str(value))
            monkeypatch.setenv("MALL_DB_ENGINE", "mysql")
            monkeypatch.delenv("MALL_MYSQL_PASSWORD_FILE", raising=False)
            db.initialize_mysql()
            with closing(open_connection({**common, "database": database}).raw) as target:
                yield target
        finally:
            administrator.execute(f"DROP DATABASE `{database}`")


@pytest.fixture
def legacy_data(tmp_path):
    source = tmp_path / "来源备份.sqlite3"
    media = tmp_path / "来源媒体"
    media.mkdir()
    target = tmp_path / "目标媒体"
    data = b"legacy binary content"
    (media / "m_image").write_bytes(data)
    with closing(sqlite3.connect(source)) as connection:
        connection.executescript(db.SCHEMA)
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("INSERT INTO settings VALUES (?, ?)", ("counterfeit_multiplier", "200"))
        for user_id, username in (("u_child", "账号AbC😀"), ("u_parent", "old-parent")):
            connection.execute(
                "INSERT INTO users(id,username,password_hash,name,role,referral_code,created_at) VALUES (?,?,?,?,?,?,?)",
                (user_id, username, "legacy-hash", "姓名😀", "user", user_id, 21),
            )
        connection.execute("UPDATE users SET referrer_id='u_parent', sales_user_id='u_parent' WHERE id='u_child'")
        connection.execute("INSERT INTO media VALUES (?,?,?,?,?,?,?,?)",
                           ("m_image", "u_child", "image", "image/png", "/old/m_image", len(data), None, 11))
        connection.execute("INSERT INTO cities (id,name) VALUES (?,?)", ("c_city", "迁" * 200))
        connection.execute("INSERT INTO merchants (id,name,city_id) VALUES (?,?,?)", ("m_merchant", "商户", "c_city"))
        connection.execute(
            "INSERT INTO products (id,name,category,city_id,merchant_id,price_cents,stock,sales_count,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("p_product", "产品", "测试", "c_city", "m_merchant", 40, 7, 3, 11, 12),
        )
        connection.execute("INSERT INTO inventory VALUES (?,?,?,?,?,?,?,?,?)",
                           ("i_event", "p_product", -3, 10, 7, "实付出库", "u_child", None, 12))
        connection.execute("INSERT INTO qrcode_cache VALUES (?,?,?,?,?)",
                           ("company:" + "cache" * 49, "image/png", b"\x00\x01\xff", "link", 11))
        connection.executemany("INSERT INTO ledgers (id,event_key,owner_type,owner_id,amount_cents,kind,created_at) VALUES (?,?,?,?,?,?,?)",
                               [("l_debit", "event", "merchant", "m_merchant", -10_000_000_000, "settlement", 11),
                                ("l_credit", "event", "platform", "platform", 10_000_000_000, "settlement", 11)])
        connection.commit()
    return source, media, target, data


def test_import_retains_business_data_and_publishes_verified_media(mysql_target, legacy_data):
    source, media, application_media, content = legacy_data
    before = hashlib.sha256(source.read_bytes()).digest()
    counts = migrate_sqlite.migrate(source, mysql_target, media, application_media)
    assert counts["users"] == 2
    assert counts["ledgers"] == 2
    assert hashlib.sha256(source.read_bytes()).digest() == before
    with mysql_target.cursor() as cursor:
        cursor.execute("SELECT username,username_fold,referrer_id,sales_user_id FROM users WHERE id='u_child'")
        assert cursor.fetchone() == ("账号AbC😀", "账号abc😀", "u_parent", "u_parent")
        cursor.execute("SELECT path FROM media WHERE id='m_image'")
        assert cursor.fetchone()[0] == str(application_media / "m_image")
        cursor.execute("SELECT data FROM qrcode_cache WHERE cache_key=%s", ("company:" + "cache" * 49,))
        assert cursor.fetchone()[0] == b"\x00\x01\xff"
        cursor.execute("SELECT amount_cents FROM ledgers ORDER BY id")
        assert [row[0] for row in cursor] == [10_000_000_000, -10_000_000_000]
        cursor.execute("SELECT value FROM settings WHERE `key`='counterfeit_multiplier'")
        assert cursor.fetchone()[0] == "200"
        cursor.execute("SELECT id,stock,sales_count FROM products")
        assert cursor.fetchone() == ("p_product", 7, 3)
        cursor.execute("SELECT id,product_id,before_quantity,after_quantity FROM inventory")
        assert cursor.fetchone() == ("i_event", "p_product", 10, 7)
    assert (application_media / "m_image").read_bytes() == content
    with pytest.raises(migrate_sqlite.MigrationError, match="already contains rows"):
        migrate_sqlite.migrate(source, mysql_target, media, application_media.with_name("second"))


def test_bad_media_rolls_back_each_insert_and_publishes_nothing(mysql_target, legacy_data):
    source, media, application_media, _ = legacy_data
    (media / "m_image").write_bytes(b"bad size")
    with pytest.raises(migrate_sqlite.MigrationError, match="size mismatch"):
        migrate_sqlite.migrate(source, mysql_target, media, application_media)
    assert not application_media.exists()
    with mysql_target.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM users")
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT value FROM settings WHERE `key`='counterfeit_multiplier'")
        assert cursor.fetchone()[0] == "100"


def test_offsetting_unbalanced_ledger_events_are_rejected(mysql_target, legacy_data):
    source, media, application_media, _ = legacy_data
    with closing(sqlite3.connect(source)) as connection:
        connection.execute("UPDATE ledgers SET event_key='different' WHERE id='l_debit'")
        connection.commit()
    with pytest.raises(migrate_sqlite.MigrationError, match="unbalanced ledger event"):
        migrate_sqlite.migrate(source, mysql_target, media, application_media)
    assert not application_media.exists()


def test_source_with_uncheckpointed_wal_is_rejected_before_target_access(legacy_data):
    source, _, _, _ = legacy_data
    source.with_name(source.name + "-wal").touch()
    with pytest.raises(migrate_sqlite.MigrationError, match="checkpointed"):
        migrate_sqlite.migrate(source, None)
