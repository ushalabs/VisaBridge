"""M09 — status source adapters.

* USCIS Case Status API: official, requires approved developer access (https://developer.uscis.gov/apis).
  Disabled until the owner supplies credentials; sandbox and production are separate settings.
* CEAC / NVC: no API is used. VisaBridge links to the official public pages and records user-confirmed status.
VisaBridge never stores government-portal passwords, never solves CAPTCHAs and never scrapes authenticated pages.
"""
import os
import re
from dataclasses import dataclass

import httpx

RECEIPT = re.compile(r"^[A-Z]{3}\d{10}$")


class AdapterDisabled(Exception):
    pass


class AdapterError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class OfficialStatus:
    receipt_last4: str
    status: str
    description: str | None
    source: str


class USCISCaseStatusAdapter:
    name = "uscis_case_status_api"

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.env = os.environ.get("VB_USCIS_API_ENV", "")  # "" (disabled) | sandbox | production
        self.client_id = os.environ.get("VB_USCIS_API_CLIENT_ID", "")
        self.client_secret = os.environ.get("VB_USCIS_API_CLIENT_SECRET", "")
        self.transport = transport
        self.base = {"sandbox": "https://api-int.uscis.gov", "production": "https://api.uscis.gov"}.get(self.env, "")

    @property
    def enabled(self) -> bool:
        return bool(self.base and self.client_id and self.client_secret)

    def describe(self) -> dict:
        return {"adapter": self.name, "enabled": self.enabled, "environment": self.env or None,
                "state": "available" if self.enabled else "disabled",
                "reason": None if self.enabled else "Requires approved USCIS developer access configured by the owner.",
                "official_link": "https://egov.uscis.gov/"}

    def lookup(self, receipt: str) -> OfficialStatus:
        if not self.enabled:
            raise AdapterDisabled("USCIS Case Status API is not configured")
        if not RECEIPT.match(receipt):
            raise AdapterError("invalid_receipt", "receipt number format is invalid")
        with httpx.Client(base_url=self.base, timeout=httpx.Timeout(10.0), transport=self.transport) as c:
            tok = c.post("/oauth/accesstoken", data={"grant_type": "client_credentials", "client_id": self.client_id,
                                                     "client_secret": self.client_secret})
            if tok.status_code in (401, 403):
                raise AdapterError("auth_failed", "USCIS API rejected the configured credentials")
            tok.raise_for_status()
            r = c.get(f"/case-status/{receipt}", headers={"authorization": f"Bearer {tok.json()['access_token']}"})
        if r.status_code == 429:
            raise AdapterError("rate_limited", "USCIS API rate limit reached; try again later")
        if r.status_code == 404:
            raise AdapterError("not_found", "USCIS has no case for this receipt number")
        if r.status_code in (401, 403):
            raise AdapterError("auth_failed", "USCIS API rejected the request")
        r.raise_for_status()
        body = r.json().get("case_status", {})
        return OfficialStatus(receipt_last4=receipt[-4:], status=str(body.get("current_case_status_text_en", ""))[:80],
                              description=str(body.get("current_case_status_desc_en", ""))[:500] or None,
                              source=f"uscis_api_{self.env}")


MANUAL_SOURCES = [
    {"adapter": "ceac_public", "state": "manual_only", "label": "CEAC visa status (Department of State)",
     "official_link": "https://ceac.state.gov/CEACStatTracker/Status.aspx",
     "reason": "Check on the official site and record what it shows. VisaBridge does not sign in to or scrape CEAC."},
    {"adapter": "nvc_correspondence", "state": "manual_only", "label": "NVC case and correspondence",
     "official_link": "https://ceac.state.gov/IV/Login.aspx",
     "reason": "Record NVC emails, fee and document review status as user-confirmed events."},
]
