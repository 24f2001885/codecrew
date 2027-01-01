"""Access grant model export for P6B Round 2.

Reuses the existing RequestAccessGrant model mapped to `request_access_grants`
so SQLAlchemy/Alembic do not define duplicate tables.
"""

import logging

from app.models.request_access_grant import RequestAccessGrant

logger = logging.getLogger(__name__)

AccessGrant = RequestAccessGrant

__all__ = ["RequestAccessGrant", "AccessGrant"]
