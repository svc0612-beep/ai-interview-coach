"""RAG 검색: 질문 글과 "뜻이 가까운" 인재상 조각을 찾습니다.

확인용 실행:  python -m backend.rag_search 카카오 "실패를 두려워하지 않는 도전"

원리
  1) 질문 글도 조각과 같은 모델로 임베딩 (숫자 1536개)
  2) DB가 VEC_DISTANCE_COSINE(조각 벡터, 질문 벡터)로 거리를 계산
     거리 0 = 뜻이 같음, 숫자가 클수록 관계없음
  3) 거리가 가까운 순으로 k개
"""
import logging
import sys

from sqlalchemy import bindparam, func, select
from openai import OpenAIError
from sqlalchemy.exc import SQLAlchemyError

from backend.build_chunks import embed
from backend import config
from backend.config import EMBEDDING_DIM
from backend.db import session_scope
from backend.models import Company, TalentChunk, Vector


logger = logging.getLogger(__name__)
MAX_DISTANCE = 0.8   # 이보다 먼 조각은 "관련 없음"으로 보고 버립니다


def search_chunks(company_id: int, query: str, k: int = 3, client=None,
                  kind: str | None = None, max_distance: float | None = None) -> list[dict]:
    query_vector = embed([query], client)[0]
    # type_=Vector 로 주면 모델의 bind_expression 덕분에 VEC_FromText('[...]')로 감싸져 DB에 갑니다.
    query_param = bindparam("query_vector", query_vector, type_=Vector(EMBEDDING_DIM))
    distance = func.VEC_DISTANCE_COSINE(TalentChunk.embedding, query_param).label("distance")
    query_stmt = select(TalentChunk.content, TalentChunk.source, distance).where(TalentChunk.company_id == company_id)
    if kind:                                      # "reference"만 찾고 싶을 때
        query_stmt = query_stmt.where(TalentChunk.kind == kind)
    with session_scope() as session:
        rows = session.execute(query_stmt.order_by(distance).limit(k)).all()
    hits = [{"content": r.content, "source": r.source, "distance": round(float(r.distance), 4)} for r in rows]
    if max_distance is not None:
        hits = [h for h in hits if h["distance"] <= max_distance]
    return hits


def safe_search(company_id: int, query: str, k: int = 3, kind: str | None = None,
                max_distance: float | None = MAX_DISTANCE) -> list[dict]:
    """면접 흐름에서 쓰는 검색. 실패해도 면접이 멈추지 않게 빈 목록을 돌려줍니다.

    RAG는 "있으면 더 좋은" 근거라서, 임베딩 API나 DB 검색이 실패하면 예전처럼 RAG 없이 진행합니다.
    """
    if not config.RAG_ENABLED:
        return []
    try:
        return search_chunks(company_id, query, k=k, kind=kind, max_distance=max_distance)
    except (SQLAlchemyError, OpenAIError, RuntimeError) as exc:
        logger.warning("RAG 검색 실패, RAG 없이 진행합니다: %s", exc)
        return []


def main() -> int:
    if len(sys.argv) < 3:
        print('사용법: python -m backend.rag_search 회사이름 "찾을 문장"')
        return 1
    name, query = sys.argv[1], sys.argv[2]
    try:
        with session_scope() as session:
            company_id = session.scalar(select(Company.id).where(Company.name == name))
        if company_id is None:
            print(f"'{name}' 회사를 찾을 수 없습니다.")
            return 1
        for i, hit in enumerate(search_chunks(company_id, query), start=1):
            print(f"{i}. 거리 {hit['distance']:.4f}  {hit['content'][:120]}")
        return 0
    except (SQLAlchemyError, RuntimeError) as exc:
        print(f"실패: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
