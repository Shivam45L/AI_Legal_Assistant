"""Create an account for an existing document owner ID."""

import getpass
import sys

from sqlalchemy import select

from . import auth, rag_pipeline


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python -m backend.create_user <identifier>", file=sys.stderr)
        return 2
    try:
        identifier = auth.normalize_identifier(sys.argv[1])
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    password = getpass.getpass("Password (minimum 8 characters): ")
    if len(password) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        return 2

    auth.create_auth_tables()
    with rag_pipeline.SessionLocal() as db:
        if db.scalar(select(auth.User.identifier).where(auth.User.identifier == identifier)):
            print("That username or email already has an account.", file=sys.stderr)
            return 1
        db.add(auth.User(identifier=identifier, password_hash=auth.hash_password(password)))
        db.commit()
    print(f"Created account for {identifier}. Existing documents owned by this ID are now accessible.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

