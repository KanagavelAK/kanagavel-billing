from datetime import datetime

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class EmailSettings(Base):
    """Gmail account used to send email, entered in Settings → Email (id is always 1).

    The App Password can be cancelled any time in the Google account without changing the
    real Gmail password.
    """

    __tablename__ = "email_settings"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    gmail_address: Mapped[str] = mapped_column(String(200))
    app_password: Mapped[str] = mapped_column(String(100))
    from_name: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime]
