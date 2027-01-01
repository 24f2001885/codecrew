"""Buyer dashboard blueprint for P6B Round 2."""

import logging

from flask import Blueprint, jsonify
from flask_login import current_user

from app.security.decorators import roles_required

logger = logging.getLogger(__name__)

buyer_bp = Blueprint("buyer", __name__, url_prefix="/buyer")


@buyer_bp.route("/dashboard")
@roles_required("buyer")
def dashboard():
    logger.info("Buyer dashboard accessed: user_id=%s", getattr(current_user, "id", None))
    return (
        jsonify(
            {
                "role": "buyer",
                "user_id": current_user.id,
                "display_name": getattr(current_user, "display_name", current_user.username),
            }
        ),
        200,
    )
