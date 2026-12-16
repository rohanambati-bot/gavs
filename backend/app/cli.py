"""Command line: `uv run python -m app.cli <command>`.

  init-db          create tables and the append-only lock
  print-sql        print Postgres DDL for the Supabase SQL editor
  seed-demo        load simulated demo data (wipes the database first)
  create-shop      create a real shop:  create-shop <shop_id> "<name>" [passcode [owner_phone]]
  staff-add SHOP USER NAME     create an individual staff login with a prompted password
  staff-list SHOP             list staff accounts and revocation status
  staff-revoke SHOP USER      revoke a staff account and its existing sessions
  verify <shop>    verify a shop's chain
  rebuild <shop>   rebuild job summaries from events and report any drift
  backup <shop>    export a shop's events to the backup folder
  lyzr-setup       create the Lyzr agents in your account (needs LYZR_API_KEY); --force makes new ones
  lyzr-check       send one small test to each Lyzr agent and print the answer and time (uses 4 runs)
  brain-eval [lang|--failing] 20 scripted conversations per language vs Gemini, Lyzr, the script -> docs/EVALS.md
  demo-eval [lang] [--brain gemini|lyzr] live practice-call brain check vs Gemini (utterances of the 16 Dec test call)
  lyzr-eval [part] live accuracy check on a throwaway copy of the demo shop (extract|calls|chat; ~70 runs)
  helpline-prompts pre-generate the static helpline prompt audio with Sarvam (uses TTS credits)
  lyzr-ids         print the saved Lyzr agent ids as .env lines, to reuse them on a server (no new agents)
  demo-reset       wipe and re-seed the demo shops now (demo mode only; the running server resets itself nightly
                   when DEMO_NIGHTLY_RESET=true, which also puts its clock back)
"""

from __future__ import annotations

import getpass
import json
import re
import sys

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.context import build_context
from app.core.security import hash_passcode, new_id
from app.db import init_db, jobs, make_engine, postgres_ddl, shops, staff_accounts, write_begin


def staff_command(ctx, cmd: str, args: list[str]) -> int:
    expected = {"staff-add": 3, "staff-list": 1, "staff-revoke": 2}
    if len(args) != expected[cmd]:
        print("Usage: staff-add SHOP USER NAME | staff-list SHOP | staff-revoke SHOP USER")
        return 2
    shop_id = args[0]
    scope = staff_accounts.c.shop_id == shop_id
    with ctx.engine.connect() as conn:
        if conn.execute(select(shops.c.id).where(shops.c.id == shop_id)).first() is None:
            print("Shop not found")
            return 2
        if cmd == "staff-list":
            for row in conn.execute(select(staff_accounts.c.username, staff_accounts.c.name,
                                           staff_accounts.c.revoked_at).where(scope).order_by(staff_accounts.c.username)):
                print(f"{row.username} — {row.name} — {'revoked' if row.revoked_at else 'active'}")
            return 0
    username = args[1].lower()
    if not re.fullmatch(r"[a-z0-9_.-]{1,40}", username):
        print("Use 1–40 letters, digits, periods, underscores or hyphens for the username")
        return 2
    if cmd == "staff-revoke":
        with write_begin(ctx.engine) as conn:
            count = conn.execute(update(staff_accounts).where(
                scope, staff_accounts.c.username == username, staff_accounts.c.revoked_at.is_(None),
            ).values(revoked_at=ctx.clock.now_iso())).rowcount
        print("Staff sign-in revoked" if count else "No active staff account with that username")
        return 0 if count else 2

    name = args[2].strip()
    if not 1 <= len(name) <= 120 or not name.isprintable():
        print("Enter a display name between 1 and 120 characters")
        return 2
    passcode = getpass.getpass("New staff password: ")
    if not 16 <= len(passcode) <= 64 or passcode != passcode.strip():
        print("Use 16–64 characters with no leading or trailing whitespace")
        return 2
    if getpass.getpass("Repeat staff password: ") != passcode:
        print("Passwords differ")
        return 2
    try:
        with write_begin(ctx.engine) as conn:
            conn.execute(insert(staff_accounts).values(id=new_id("staff"), shop_id=shop_id, username=username,
                                                      name=name, passcode_hash=hash_passcode(passcode)))
    except IntegrityError:
        print("That username is already reserved in this shop")
        return 2
    print(f"Created {username} for {shop_id}")
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    if argv in (["--help"], ["-h"]):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "print-sql":
        print(postgres_ddl())
        return 0
    settings = get_settings()
    if cmd in {"seed-demo", "demo-reset"} and not settings.demo_mode:
        print("refused: DEMO_MODE is off")
        return 2
    if cmd == "init-db":
        engine = make_engine(settings.database_url)
        try:
            init_db(engine)
        finally:
            engine.dispose()
        print("ok")
        return 0
    ctx = build_context(settings)
    if cmd in {"verify", "backup", "rebuild"}:
        if len(args) != 1:
            print(f"usage: {cmd} SHOP_ID")
            return 2
        with ctx.engine.connect() as conn:
            if conn.scalar(select(shops.c.id).where(shops.c.id == args[0])) is None:
                print("Unknown shop ID")
                return 2
    if cmd == "seed-demo":
        from app.seed import seed_demo, wipe

        wipe(ctx)
        print(json.dumps(seed_demo(ctx)))
    elif cmd == "create-shop":
        from app.services.directory import create_shop

        if not 2 <= len(args) <= 4:
            print('usage: create-shop SHOP_ID "Shop name" [passcode [owner_phone]]')
            return 2
        shop_id, name = args[:2]
        passcode = args[2] if len(args) >= 3 else getpass.getpass("New shop password: ")
        if settings.app_env == "prod" and not 16 <= len(passcode) <= 64:
            print("Use a shop password between 16 and 64 characters")
            return 2
        with write_begin(ctx.engine) as conn:
            create_shop(conn, ctx.clock, shop_id=shop_id, name=name, passcode=passcode,
                        owner_phone=args[3] if len(args) > 3 else None)
        print(f"created {shop_id}")
    elif cmd in {"staff-add", "staff-list", "staff-revoke"}:
        return staff_command(ctx, cmd, args)
    elif cmd == "verify":
        from app.services.ledger import verify

        report = verify(ctx, args[0])
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["ok"] else 1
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
    elif cmd == "lyzr-ids":
        saved = dict(ctx.setting("lyzr_agents", {}) or {})
        for role in ("extract", "note", "call", "chat"):
            print(f"LYZR_AGENT_{role.upper()}={saved.get(role) or ''}")
    elif cmd == "demo-reset":
        from app.services.demo_reset import reset_demo

        print(json.dumps(reset_demo(ctx)))
    elif cmd == "backup":
        from app.services.ledger import run_backup

        print(json.dumps(run_backup(ctx, args[0])))
    elif cmd == "helpline-prompts":
        from app.helpline.prompts import PROMPTS, get_audio, static_keys

        before = ctx.sarvam.meter.used()
        todo = [(k, lang) for lang in PROMPTS for k in static_keys(lang)]
        ready = sum(get_audio(ctx, k, None, lang) is not None for k, lang in todo)
        after, (day_left, total_left) = ctx.sarvam.meter.used(), ctx.sarvam.meter.left()
        print(f"{ready}/{len(todo)} static prompts ready; {after[1] - before[1]} characters sent to Sarvam this run "
              f"({after[1]} in total); left under the caps: {day_left} today, {total_left} in total")
    elif cmd == "lyzr-setup":
        return _lyzr_setup(ctx, force="--force" in args)
    elif cmd == "lyzr-check":
        return _lyzr_check(ctx)
    elif cmd == "brain-eval":
        from app.evals_brain import rerun_failing
        from app.evals_brain import run as brain_eval

        if args and args[0] == "--failing":  # only what failed in the last full run (free-tier friendly)
            return rerun_failing(ctx)
        return brain_eval(ctx, args[0] if args else None)
    elif cmd == "demo-eval":
        from app.evals_demo import run as demo_eval

        brain = args[args.index("--brain") + 1] if "--brain" in args else "gemini"
        langs = [a for a in args if a in ("en", "hi", "te", "kn")]
        return demo_eval(ctx, langs[0] if langs else None, brain=brain)
    elif cmd == "lyzr-eval":
        from app.evals import run

        return run(ctx, args[0] if args else None)
    else:
        print(__doc__)
        return 1
    return 0


def _lyzr_setup(ctx, *, force: bool) -> int:
    from app.integrations.gemini import LLMUnavailable
    from app.integrations.lyzr_agents import AGENTS

    if not ctx.lyzr.configured:
        print("LYZR_API_KEY is not set in backend/.env")
        return 1
    saved = dict(ctx.setting("lyzr_agents", {}) or {})
    for task, spec in AGENTS.items():
        if saved.get(task) and not force:
            print(f"{task:8} already set up: {saved[task]}")
            continue
        try:
            saved[task] = ctx.lyzr.create_agent(spec)
        except LLMUnavailable as exc:
            print(f"{task:8} FAILED: {exc}")
            ctx.put_setting("lyzr_agents", saved)
            return 1
        print(f"{task:8} created: {saved[task]}  ({spec['name']})")
        ctx.put_setting("lyzr_agents", saved)
    print(f"model {ctx.settings.lyzr_model}; ids saved in the database. Restart the backend to use them.")
    return 0


def _lyzr_check(ctx) -> int:
    import time

    from app.integrations.gemini import LLMUnavailable

    tests = {
        "extract": 'RULES:\nReturn JSON.\n\nINPUT:\nSaid: Ramesh ko 62.4 gram 22 carat\n\nReply with ONLY '
                   'one JSON object with keys "karigar_name", "weight_g", "karat".',
        "note": "RULES:\nOne short sentence, neutral.\n\nINPUT:\nFacts: excess 1.620 g\n\nReply with the text only.",
        "call": 'RULES:\nReply with ONLY {"say": "...", "tool": null, "end": null}.\n\nINPUT:\n'
                '{"conversation": [{"who": "karigar", "text": "haan ji"}]}',
        "chat": "RULES:\nAnswer in one line from FACTS.\n\nINPUT:\nFACTS: {\"money_owed_total\": \"₹5,053\"}\n"
                "Karigar's message: kitna baaki hai?",
    }
    ok = True
    for task, msg in tests.items():
        if not ctx.lyzr.ready(task):
            print(f"{task:8} not set up (run lyzr-setup)")
            ok = False
            continue
        t0 = time.monotonic()
        try:
            out = ctx.lyzr.chat(task, msg)
            print(f"{task:8} ok  {time.monotonic() - t0:5.1f}s  {out[:120]!r}")
        except LLMUnavailable as exc:
            print(f"{task:8} FAILED {time.monotonic() - t0:5.1f}s  {exc}")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
