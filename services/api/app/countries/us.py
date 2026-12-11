"""United States consular-processing adapter (family-sponsored)."""
from datetime import date, timedelta

from app.cases.models import CATEGORIES, FULLY_SUPPORTED, IMMEDIATE_RELATIVE, STAGES
from app.countries.base import CaseFacts, PendingAction, RoadmapStep

NVC = "https://travel.state.gov/content/travel/en/us-visas/immigrate/the-immigrant-visa-process.html"
VB = "https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html"

CATEGORY_INFO = {
    "F1": "Unmarried sons/daughters (21+) of US citizens",
    "F2A": "Spouses and children (under 21) of permanent residents",
    "F2B": "Unmarried sons/daughters (21+) of permanent residents",
    "F3": "Married sons/daughters of US citizens",
    "F4": "Brothers and sisters of adult US citizens",
    "IR1": "Spouse of a US citizen", "CR1": "Spouse of a US citizen (conditional)",
    "IR2": "Child (under 21) of a US citizen", "CR2": "Stepchild of a US citizen (conditional)",
    "IR5": "Parent of an adult US citizen",
}

# Ordered steps: (key, title, parallel group, stage, mode). mode "at" = done once the case reaches that stage;
# "after" = done once the case has moved past that stage. Users can also confirm steps individually.
STEPS = [
    ("petition_approved", "I-130 petition approved", "petition", "petition_approved", "at"),
    ("nvc_case_created", "NVC case created and welcome letter received", "nvc", "nvc_processing", "at"),
    ("aos_fee_paid", "Affidavit of Support fee paid", "nvc-fees", "nvc_processing", "after"),
    ("iv_fee_paid", "Immigrant visa fee paid (per applicant)", "nvc-fees", "nvc_processing", "after"),
    ("affidavit_submitted", "Affidavit of Support and financial evidence submitted", "nvc-docs", "nvc_processing", "after"),
    ("ds260_submitted", "DS-260 submitted for every applicant", "nvc-docs", "nvc_processing", "after"),
    ("civil_docs_submitted", "Civil documents uploaded to the official portal", "nvc-docs", "nvc_processing", "after"),
    ("documentarily_qualified", "Documentarily qualified (DQ)", "dq", "documentarily_qualified", "at"),
    ("visa_available", "Priority date current under the Final Action Dates chart", "availability", None, "after"),
    ("interview_scheduled", "Interview scheduled by NVC/embassy", "interview", "interview_scheduled", "at"),
    ("medical_exam", "Medical exam with an approved panel physician", "interview-prep", "interview_scheduled", "after"),
    ("interview_attended", "Interview attended", "interview", "interview_completed", "at"),
    ("visa_issued", "Visa issued", "issuance", "visa_issued", "at"),
    ("entered_us", "Entered the United States / immigrant fee paid", "arrival", "entered_us", "at"),
]


class USAdapter:
    code, name, supported = "US", "United States", True

    def categories(self) -> list[dict]:
        return [{"code": c, "label": CATEGORY_INFO[c], "derivatives_allowed": c not in IMMEDIATE_RELATIVE,
                 "fully_supported": c in FULLY_SUPPORTED} for c in CATEGORIES]

    def roadmap(self, f: CaseFacts) -> list[RoadmapStep]:
        stage_idx = STAGES.index(f.stage) if f.stage in STAGES else 0
        out: list[RoadmapStep] = []
        current_set = False
        for key, title, group, stage, mode in STEPS:
            reached = stage is not None and (STAGES.index(stage) <= stage_idx if mode == "at"
                                             else STAGES.index(stage) < stage_idx)
            if key == "visa_available":
                status = "done" if key in f.done_keys else "upcoming"
                note = "Check the Visa Bulletin page; VisaBridge never infers availability from a checkbox alone."
                out.append(RoadmapStep(key, title, status, group, VB, note))
                continue
            if key == "petition_approved" and f.approval_date:
                reached = True
            done = reached or key in f.done_keys
            if done:
                status = "done"
            elif not current_set:
                status, current_set = "current", True
            else:
                status = "upcoming"
            out.append(RoadmapStep(key, title, status, group, NVC))
        # Parallel steps: everything in the same NVC group as the current step is also "current".
        current_groups = {s.group for s in out if s.status == "current"}
        if current_groups & {"nvc-fees", "nvc-docs"}:
            current_groups |= {"nvc-fees", "nvc-docs"}
        return [RoadmapStep(s.key, s.title, "current", s.group, s.source_url, s.note)
                if s.status == "upcoming" and s.group in current_groups else s for s in out]

    def pending_actions(self, f: CaseFacts) -> list[PendingAction]:
        today = f.today or date.today()
        acts: list[PendingAction] = []
        if f.category not in FULLY_SUPPORTED:
            acts.append(PendingAction("category_limited", f"{f.category} has limited automated support",
                                      "warning", detail="Tracking works; finance and CSPA results for this category "
                                      "need professional review."))
        if f.priority_date is None:
            acts.append(PendingAction("priority_date_missing", "Add the priority date from the I-797 approval notice",
                                      "warning"))
        if not f.consular_post:
            acts.append(PendingAction("post_missing", "Select the consular post", "info"))
        principals = [a for a in f.applicants if a["role"] == "principal"]
        if not principals:
            acts.append(PendingAction("principal_missing", "Add the principal beneficiary", "warning"))
        for a in f.applicants:
            aid = str(a["id"])
            if a.get("date_of_birth") is None:
                acts.append(PendingAction("dob_missing", "Add date of birth", "warning", aid))
            exp = a.get("passport_expiry")
            if exp is None:
                acts.append(PendingAction("passport_missing", "Add passport expiry date", "info", aid))
            elif exp < today:
                acts.append(PendingAction("passport_expired", "Passport has expired", "urgent", aid))
            elif exp < today + timedelta(days=183):
                acts.append(PendingAction("passport_expiring", "Passport expires within 6 months", "warning", aid))
            if a["role"] == "derivative" and a["relationship_to_principal"] == "child":
                dob = a.get("date_of_birth")
                if dob and _age_on(dob, today) >= 18:
                    acts.append(PendingAction(
                        "cspa_review", "Child derivative is 18 or older: run the CSPA worksheet", "urgent", aid,
                        "Age-out depends on CSPA age, not biological age. VisaBridge never removes a derivative "
                        "automatically."))
                if a.get("marital_status") not in (None, "single", "divorced", "widowed", "annulled"):
                    acts.append(PendingAction("derivative_marital", "Derivative child marital status needs review",
                                              "urgent", aid, "A child derivative generally must be unmarried; "
                                              "this is flagged for review, not decided."))
        if f.category in IMMEDIATE_RELATIVE and any(a["role"] == "derivative" for a in f.applicants):
            acts.append(PendingAction("ir_derivative", "Immediate-relative categories have no derivative "
                                      "beneficiaries", "urgent", detail="Each family member generally needs their own "
                                      "petition. Review before continuing."))
        return acts


def _age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
