from app.countries.base import UnsupportedAdapter
from app.countries.us import USAdapter

ADAPTERS = {
    "US": USAdapter(),
    "CA": UnsupportedAdapter("CA", "Canada", "IRCC"),
    "GB": UnsupportedAdapter("GB", "United Kingdom", "UKVI"),
    "AU": UnsupportedAdapter("AU", "Australia", "Department of Home Affairs"),
}


def get_adapter(code: str):
    return ADAPTERS[code]
