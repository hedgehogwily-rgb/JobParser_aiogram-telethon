from sqlalchemy import String, BigInteger
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from uuid import UUID
from sqlalchemy import text


from db import Base

class StopIds(Base):
    __tablename__ = "stop_ids"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    nickname: Mapped[str] = mapped_column(String, unique=True, nullable=True)
    stop_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)