"""Small operator CLI: create schema, seed reference data, deactivate a tag."""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select

from .db import SessionLocal, create_all
from .models import TagDefinition
from .seed import seed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crm-cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create tables")
    sub.add_parser("seed", help="insert tag dictionary v1 and 20 companies (idempotent)")
    deact = sub.add_parser("deactivate-tag", help="deactivate one tag by group and name")
    deact.add_argument("--group", required=True)
    deact.add_argument("--name", required=True)
    args = parser.parse_args(argv)

    if args.cmd == "init-db":
        create_all()
        print("schema ready")
        return 0

    if args.cmd == "seed":
        create_all()
        with SessionLocal() as session:
            created = seed(session)
        print(json.dumps(created, ensure_ascii=False))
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
