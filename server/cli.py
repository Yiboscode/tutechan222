"""Explicit maintenance commands; never seed privileged defaults on server startup."""
import argparse
import getpass
import json
from . import auth, commerce, db


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init-db", "init-admin", "expire-orders", "check-ledger"])
    parser.add_argument("--username")
    parser.add_argument("--name", default="平台管理员")
    args = parser.parse_args()
    if args.command == "init-db":
        db.initialize_mysql()
        print("MySQL schema initialized")
        return
    db.init_db()
    password_hash_value = None
    if args.command == "init-admin":
        if not args.username:
            parser.error("--username is required")
        # R2-005: prompt and hash BEFORE taking the write lock; waiting for
        # interactive input inside BEGIN IMMEDIATE would block every write of a
        # running service.
        password = getpass.getpass("Initial administrator password (10+ characters): ")
        password_hash_value = auth.password_hash(password)
    with db.transaction() as conn:
        if args.command == "init-admin":
            user = auth.create_user(conn, username=args.username, password=None, name=args.name, role="admin", password_hash_value=password_hash_value)
            db.audit(conn, user, "system.admin_bootstrap", "user", user["id"])
            print(json.dumps({"id": user["id"], "username": user["username"]}))
        elif args.command == "expire-orders":
            commerce.expire_pending(conn)
            print("Expired reservations processed")
        else:
            balance = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers").fetchone()[0]
            print(json.dumps({"ledger_balance_cents": balance}))
            if balance:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
