"""Offline restore for large signed per-user archives; run as the service user."""

import argparse
from core import db, one, restore

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("archive")
    args = parser.parse_args()
    with db() as c:
        u = one(c, "select id from users where email=?", args.email.lower())
    if not u:
        raise SystemExit("Unknown account")
    if input("Replace checks for this account? Type RESTORE: ") == "RESTORE":
        restore(u["id"], args.archive)
        print("OK")
