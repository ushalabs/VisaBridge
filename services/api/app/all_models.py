"""Import every model module so metadata is complete (Alembic, tests)."""
from app.auth import models as auth_models  # noqa: F401
from app.cases import models as case_models  # noqa: F401
from app.core import audit  # noqa: F401
from app.cspa import models as cspa_models  # noqa: F401
from app.documents import models as document_models  # noqa: F401
from app.family import models as family_models  # noqa: F401
from app.finance import models as finance_models  # noqa: F401
from app.forecasting import models as forecasting_models  # noqa: F401
from app.jobs import models as job_models  # noqa: F401
from app.policies import models as policy_models  # noqa: F401
from app.visa_bulletin import models as visa_bulletin_models  # noqa: F401
