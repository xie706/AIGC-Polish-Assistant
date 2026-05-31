from datetime import datetime

from sqlalchemy.orm import Session

from app.config import settings
from app.models.models import User
from app.utils.auth import generate_access_link


def get_or_create_local_user(db: Session) -> User:
    """Create and return a stable local bypass user for auth-disabled mode."""
    card_key = settings.LOCAL_BYPASS_CARD_KEY or "LOCAL-ACCESS"
    user = db.query(User).filter(User.card_key == card_key).first()

    if not user:
        user = User(
            card_key=card_key,
            access_link=generate_access_link(card_key),
            is_active=True,
            usage_limit=0,  # 0 means unlimited usage in this project
            usage_count=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    if not user.is_active:
        user.is_active = True

    user.last_used = datetime.utcnow()
    db.commit()
    db.refresh(user)
    return user
