"""Command line: `uv run python -m app.cli <command>`.

  init-db          create tables and the append-only lock
  print-sql        print Postgres DDL for the Supabase SQL editor
  seed-demo        load simulated demo data (wipes the database first)
  create-shop      create a real shop:  create-shop <shop_id> "<name>" <passcode> [owner_phone]
  verify <shop>    verify a shop's chain
  rebuild <shop>   rebuild job summaries from events and report any drift
  backup <shop>    export a shop's events to the backup folder
"""

from __future__ import annotations

import json
import sys

from sqlalchemy import select, update

from app.config import get_settings
from app.context import build_context
from app.db import jobs, postgres_ddl, write_begin


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd == "print-sql":
        print(postgres_ddl())
        return 0
    ctx = build_context(get_settings())
    if cmd == "init-db":
        print("ok")
    elif cmd == "seed-demo":
        from app.seed import seed_demo, wipe

        wipe(ctx)
        print(json.dumps(seed_demo(ctx)))
    elif cmd == "create-shop":
        from app.services.directory import create_shop

        shop_id, name, passcode = args[0], args[1], args[2]
        with write_begin(ctx.engine) as conn:
            create_shop(conn, ctx.clock, shop_id=shop_id, name=name, passcode=passcode,
                        owner_phone=args[3] if len(args) > 3 else None)
        print(f"created {shop_id}")
    elif cmd == "verify":
        from app.services.ledger import verify

        print(json.dumps(verify(ctx, args[0]), indent=2, ensure_ascii=False))
    elif cmd == "rebuild":
        from app.services.store import rebuild_job_state

        drift = 0
        with write_begin(ctx.engine) as conn:
            for row in conn.execute(select(jobs.c.id, jobs.c.state).where(jobs.c.shop_id == args[0])).all():
                fresh = rebuild_job_state(conn, row.id)
                if fresh != row.state:
                    drift += 1
                    conn.execute(update(jobs).where(jobs.c.id == row.id).values(state=fresh, status=fresh["status"],
                                                                                 due_date=fresh["due_date"]))
        print(f"rebuilt; {drift} job(s) had drifted")
    elif cmd == "backup":
        from app.services.ledger import run_backup

        print(json.dumps(run_backup(ctx, args[0])))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
