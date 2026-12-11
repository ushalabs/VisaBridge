"""M12 — civil document audit (pure). Flags inconsistencies for human review; never decides authenticity."""
import re
import unicodedata
from datetime import date

# Common romanisation variants of names used in Pakistan. A match means "possibly the same name — review",
# never an adverse finding.
VARIANT_GROUPS = [
    {"muhammad", "mohammad", "mohammed", "muhammed", "mohamed", "mohd", "md"},
    {"ahmad", "ahmed"}, {"hussain", "husain", "hussein", "husayn"}, {"rehman", "rahman"},
    {"fatima", "fatimah"}, {"ayesha", "aisha", "aysha", "ayisha"}, {"khan"}, {"ali"},
    {"syed", "sayed", "sayyid", "said"}, {"chaudhry", "chaudhary", "choudhry", "chaudri"},
    {"qureshi", "quraishi", "qurashi"}, {"bibi", "bi"}, {"zainab", "zaynab"}, {"usman", "osman", "uthman"},
]
CANON = {v: sorted(g)[0] for g in VARIANT_GROUPS for v in g}


def normalize(name: str) -> list[str]:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return [t for t in re.split(r"[^a-z]+", s) if t]


def compare_names(expected: str, found: str) -> str:
    """exact | variant | partial | different"""
    a, b = normalize(expected), normalize(found)
    if not a or not b:
        return "different"
    if a == b or sorted(a) == sorted(b):
        return "exact"
    ca, cb = sorted(CANON.get(t, t) for t in a), sorted(CANON.get(t, t) for t in b)
    if ca == cb:
        return "variant"
    if set(ca) & set(cb):
        return "partial"
    return "different"


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def applies(rule: str, applicant: dict, today: date) -> str:
    """yes | no | unknown"""
    if rule == "every_applicant":
        return "yes"
    if rule == "age_16_plus":
        if applicant.get("date_of_birth") is None:
            return "unknown"
        return "yes" if age_on(applicant["date_of_birth"], today) >= 16 else "no"
    if rule == "married":
        ms = applicant.get("marital_status")
        return "unknown" if ms is None else "yes" if ms == "married" else "no"
    if rule == "previously_married":
        ms = applicant.get("marital_status")
        return "unknown" if ms is None else "yes" if ms in ("divorced", "widowed", "annulled") else "unknown" if ms == "married" else "no"
    return "unknown"


def audit_applicant(applicant: dict, docs: list[dict], items: list[dict], today: date) -> list[dict]:
    full_name = f"{applicant['given_name']} {applicant['family_name']}"
    out = []
    for it in items:
        need = applies(it["applies_to"], applicant, today)
        mine = [d for d in docs if d["category"] == it["category"]]
        row = {"key": it["key"], "title": it["title"], "requirement": it["requirement"], "applies": need,
               "documents": [d["id"] for d in mine], "flags": [], "note": it.get("condition") or it.get("note"),
               "unresolved_source_conflict": bool(it.get("unresolved_conflict"))}
        if need == "no":
            row["state"] = "not_applicable"
        elif not mine:
            row["state"] = "missing" if (it["requirement"] == "required" or need == "yes") else "unknown"
        else:
            row["state"] = "uploaded"
        for d in mine:
            if d.get("name_on_document"):
                cmp = compare_names(full_name, d["name_on_document"])
                if cmp == "variant":
                    row["flags"].append({"code": "name_transliteration", "severity": "review", "document": d["id"],
                                         "text": "Name spelling differs in a way common for transliteration. "
                                                 "Review; this is not an error by itself."})
                elif cmp in ("partial", "different"):
                    row["flags"].append({"code": "name_mismatch", "severity": "warning", "document": d["id"],
                                         "text": "Name on the document does not match the profile. "
                                                 "Check whether a correction or explanation is needed."})
            if d.get("date_of_birth_on_document") and applicant.get("date_of_birth") and \
                    d["date_of_birth_on_document"] != applicant["date_of_birth"].isoformat():
                row["flags"].append({"code": "dob_mismatch", "severity": "warning", "document": d["id"],
                                     "text": "Date of birth on the document differs from the profile."})
            if it.get("expiry_check") and d.get("expires_on"):
                exp = date.fromisoformat(d["expires_on"])
                if exp < today:
                    row["flags"].append({"code": "expired", "severity": "warning", "document": d["id"], "text": "Document has expired."})
                elif (exp - today).days < 183:
                    row["flags"].append({"code": "expiring", "severity": "review", "document": d["id"], "text": "Expires within 6 months."})
            if d["mime_type"] != "application/pdf":
                row["flags"].append({"code": "check_readability", "severity": "review", "document": d["id"],
                                     "text": "Image upload: check that every page and edge is legible."})
            if d["category"] in ("birth_certificate", "marriage_certificate", "divorce_decree") and (d.get("page_count") or 0) < 2:
                row["flags"].append({"code": "translation_pages", "severity": "review", "document": d["id"],
                                     "text": "Only one page: make sure the English translation is included if required."})
        out.append(row)
    return out
