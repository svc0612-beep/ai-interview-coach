"""SQLAlchemy ORM 엔진과 Session."""
import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.config import mariadb_settings


class Base(DeclarativeBase):  # 2단계의 모든 테이블 클래스가 이걸 상속해요
    pass


def _database_url():
    test_url = os.getenv("TEST_DATABASE_URL")  # 테스트용. 평소엔 비워 둠
    if test_url:
        return test_url
    s = mariadb_settings()
    return URL.create(
        "mariadb+mariadbconnector",
        username=s["user"], password=s["password"],
        host=s["host"], port=s["port"], database=s["database"],
    )


DATABASE_URL = _database_url()

if os.getenv("TEST_DATABASE_URL"):
    engine = create_engine(DATABASE_URL)
else:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,   # 끊긴 연결 자동 확인
        pool_recycle=1800,    # 30분마다 연결 새로 만들기
        connect_args={"connect_timeout": 5},
    )

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope():
    """with 블록이 정상 종료되면 commit, 예외가 나면 rollback."""
    with SessionLocal() as session:
        with session.begin():
            yield session