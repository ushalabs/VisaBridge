from app.forecasting.service import seed_synthetic


def seed(db, case, users) -> None:
    seed_synthetic(db)
