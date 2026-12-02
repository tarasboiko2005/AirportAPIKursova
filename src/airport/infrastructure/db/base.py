from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from airport.config import get_settings


class Base(DeclarativeBase):
    pass


# Рушій створюється один раз на процес: це пул з'єднань, а не саме з'єднання.
engine = create_async_engine(get_settings().database_url)
session_factory = async_sessionmaker(engine, expire_on_commit=False)
