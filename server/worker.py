"""Run from systemd timer: python -m server.worker (credentials via env)."""
import json
from . import db
from .integrations import process_outbox, reconcile_payments
from .profitsharing import process_pending

def main():
    db.init_db()
    reconciliation = reconcile_payments()
    result = {**process_outbox(), "reconciliation": reconciliation, "profitsharing": process_pending()}
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(1 if result['errors'] or reconciliation['errors'] or result['profitsharing']['errors'] else 0)

if __name__ == '__main__':
    main()
