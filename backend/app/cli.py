"""Small operator CLI: create schema, seed reference data, deactivate a tag."""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import delete, select, update

from .db import SessionLocal, engine
from .migrations_runner import apply_migrations
from .models import CompanyTag, TagDefinition, TimelineEvent
from .seed import seed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crm-cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create tables")
    sub.add_parser("seed", help="insert tag dictionary v1 and 20 companies (idempotent)")
    sub.add_parser("reset-baseline", help="restore the documented baseline (tags active, no history, reseeded)")
    deact = sub.add_parser("deactivate-tag", help="deactivate one tag by group and name")
    deact.add_argument("--group", required=True)
    deact.add_argument("--name", required=True)
    args = parser.parse_args(argv)

    if args.cmd == "init-db":
        applied = apply_migrations(engine)
        print(json.dumps({"applied": applied}, ensure_ascii=False))
        return 0

    if args.cmd == "seed":
        apply_migrations(engine)
        with SessionLocal() as session:
            created = seed(session)
        print(json.dumps(created, ensure_ascii=False))
        return 0

    if args.cmd == "reset-baseline":
        apply_migrations(engine)
        with SessionLocal() as session:
            session.execute(delete(TimelineEvent))
            session.execute(delete(CompanyTag))
            session.execute(update(TagDefinition).values(active=True))
            session.commit()
            created = seed(session)
        print(json.dumps({"reset": True, "seeded": created}, ensure_ascii=False))
        return 0

    if args.cmd == "deactivate-tag":
        with SessionLocal() as session:
            tag = session.scalar(
                select(TagDefinition).where(
                    TagDefinition.group_key == args.group, TagDefinition.name == args.name
                )
            )
            if tag is None:
                print("tag not found", file=sys.stderr)
                return 2
            tag.active = False
            session.commit()
            print(json.dumps({"id": tag.id, "group_key": tag.group_key, "name": tag.name}, ensure_ascii=False))
            return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
