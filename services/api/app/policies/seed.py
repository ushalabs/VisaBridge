from app.policies.registry import import_files


def seed(db, case, users) -> None:
    import_files(db, publish=True)
