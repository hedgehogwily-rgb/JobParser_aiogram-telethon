# db/models.py
from sqlalchemy import BigInteger, String, DateTime, Boolean, Text
from datetime import datetime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import JSONB
from .mixins import TimestampMixin

from ..base import Base

class AdminMailing(Base, TimestampMixin):
    __tablename__ = "admin_mailings"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    task_name: Mapped[str] = mapped_column(String, nullable=True)
    taskiq_id: Mapped[str] = mapped_column(String, unique=True, nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    run_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    executed: Mapped[bool] = mapped_column(Boolean, default=False)
    file_id: Mapped[str] = mapped_column(String, nullable=True)
    keyboard: Mapped[str] = mapped_column(String, nullable=True)
    segment: Mapped[dict] = mapped_column(JSONB, nullable=True)