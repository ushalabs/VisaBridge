"""Synthetic finance data for the demo case (explicitly fictional)."""
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.cases.models import CaseMembership
from app.family.models import Applicant
from app.finance.models import Asset, HouseholdMember, SponsorAssignment, SponsorHousehold


def seed(db, case, users) -> None:
    pet = SponsorHousehold(case_id=case.id, label="Petitioner household (synthetic)", role="petitioner",
                           owner_user_id=None, geography="contiguous", sponsor_domicile_us=True,
                           sponsor_age_18_plus=True, sponsor_is_usc=True, current_income=Decimal("52000.00"),
                           current_income_source="employment", income_continuing=True, vehicles_owned=1)
    db.add(pet)
    db.flush()
    for a in db.execute(select(Applicant).where(Applicant.case_id == case.id)).scalars():
        db.add(SponsorAssignment(household_id=pet.id, applicant_id=a.id))
    db.add(HouseholdMember(household_id=pet.id, label="Spouse (synthetic)", relationship="spouse",
                           date_of_birth=date(1975, 3, 3), will_sign_i864a=True, current_income=Decimal("9000.00")))
    db.add(Asset(household_id=pet.id, kind="savings", description="Synthetic savings account",
                 gross_value=Decimal("40000.00"), valuation_date=date(2026, 11, 30), convertible_within_one_year=True))
    js = SponsorHousehold(case_id=case.id, label="Joint sponsor household (synthetic)", role="joint_sponsor",
                          owner_user_id=users["sponsor"].id, geography="contiguous")
    db.add(js)
    db.flush()
    db.add(CaseMembership(case_id=case.id, user_id=users["sponsor"].id, role="sponsor", household_id=js.id))
