"""면접 코치 DB 초기화: python -m backend.init_db

1) ORM으로 새 테이블 6개를 만듭니다. (이미 있으면 건너뜀, 기존 테이블은 변경/삭제하지 않음)
2) data/companies.json의 회사와 인재상을 넣습니다. (같은 이름의 회사가 이미 있으면 건너뜀)
"""
import json
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.db import Base, engine, session_scope
from backend.models import Company, TalentCriterion

COMPANIES_PATH = Path(__file__).resolve().parent.parent / "data" / "companies.json"


def create_tables() -> None:
    # checkfirst=True: 이미 있는 테이블은 만들지 않습니다.
    Base.metadata.create_all(bind=engine, checkfirst=True)


def seed_companies(path: Path = COMPANIES_PATH) -> int:
    """새로 넣은 회사 수를 돌려줍니다."""
    data = json.loads(path.read_text(encoding="utf-8"))
    added = 0
    with session_scope() as session:
        for item in data["companies"]:
            exists = session.scalar(select(Company.id).where(Company.name == item["name"]))
            if exists is not None:
                continue
            company = Company(
                name=item["name"],
                industry=item["industry"],
                is_sample=item.get("is_sample", False),
            )
            # 인재상 항목은 JSON 순서대로 order_no를 붙입니다.
            for order_no, c in enumerate(item["criteria"], start=1):
                company.criteria.append(TalentCriterion(
                    order_no=order_no,
                    name=c["name"],
                    description=c["description"],
                    source_url=c["source_url"],
                    collected_at=c["collected_at"],
                ))
            session.add(company)
            added += 1
    return added


def main() -> int:
    try:
        print("[1/2] 면접 코치 테이블 생성 (기존 테이블은 그대로 둡니다)")
        create_tables()
        print("[2/2] 회사/인재상 데이터 입력")
        added = seed_companies()
        print(f"초기화 성공: 새 회사 {added}곳 추가")
        return 0
    except (SQLAlchemyError, OSError, ValueError, KeyError) as exc:
        print(f"초기화 실패: {exc}", file=sys.stderr)
        print("MariaDB가 켜져 있는지, .env의 포트/비밀번호가 맞는지 확인하세요.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
