"""Policy CLI: `python -m app.cli policies-validate` / `policies-import`."""
import sys

from app.core.db import session_factory
from app.policies.registry import import_files, load_files, validate_doc


def validate() -> int:
    bad = 0
    for doc in load_files():
        errs = validate_doc(doc)
        print(f"{doc.get('dataset')}@{doc.get('version')}: {'OK' if not errs else errs}")
        bad += bool(errs)
    return 1 if bad else 0


def do_import(*args: str) -> int:
    """Bootstrap import. Initial engineering-transcribed datasets are published so the engine can run; later
    versions should be imported as drafts (`--draft`) and go through the admin approval flow."""
    publish = "--draft" not in args
    with session_factory()() as db, db.begin():
        done = import_files(db, publish=publish)
    print("imported:", done or "nothing new")
    return 0


COMMANDS = {"policies-validate": validate, "policies-import": do_import}

if __name__ == "__main__":
    sys.exit(validate())
