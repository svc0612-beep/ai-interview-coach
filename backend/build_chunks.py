"""RAG 준비: 인재상 원문을 조각내고 임베딩해서 talent_chunks에 저장합니다.

실행:  python -m backend.build_chunks           (전체 회사)
       python -m backend.build_chunks 카카오     (한 회사만)

흐름 (회사마다)
  1) 조각 만들기: 인재상 항목 1개 = 조각 1개, data/companies.json의 reference_text는 길이로 잘라 조각 여러 개
  2) 임베딩: 조각 글을 한 번에 OpenAI에 보내 숫자 1536개씩 받기 (API 1번 호출)
  3) 저장: 그 회사의 예전 조각을 지우고 새 조각을 넣기 → 여러 번 실행해도 중복이 생기지 않음
"""
import json
import re
import sys

from openai import OpenAI
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from backend.config import EMBEDDING_DIM, EMBEDDING_MODEL, require_api_key
from backend.db import session_scope
from backend.init_db import COMPANIES_PATH
from backend.models import Company, TalentChunk

MAX_CHUNK_CHARS = 400   # 조각 하나의 최대 글자 수 (너무 길면 검색이 뭉툭해짐)


def split_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """긴 글을 문장 단위로 끊어 max_chars 안쪽 조각들로 묶습니다."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?。])\s+|\s+/\s+", text) if s.strip()]
    chunks, current = [], ""
    for sentence in sentences:
        if current and len(current) + 1 + len(sentence) > max_chars:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def make_chunks(company: Company, reference_text: str = "") -> list[dict]:
    """회사 1곳의 조각 목록. 조각 글 맨 앞에 회사 이름을 붙여, 조각만 봐도 어느 회사 얘기인지 알게 합니다."""
    chunks = []
    for c in company.criteria:
        chunks.append({"kind": "criterion", "source": c.source_url,
                       "content": f"[{company.name} 인재상] {c.name}: {c.description}"})
    source = company.criteria[0].source_url if company.criteria else ""
    for part in split_text(reference_text):
        chunks.append({"kind": "reference", "source": source,
                       "content": f"[{company.name} 참고] {part}"})
    return chunks


def embed(texts: list[str], client=None) -> list[list[float]]:
    """여러 글을 한 번에 임베딩합니다. 돌려주는 순서 = 넣은 순서."""
    client = client or OpenAI(api_key=require_api_key(), timeout=60.0, max_retries=2)
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    vectors = [item.embedding for item in sorted(response.data, key=lambda d: d.index)]
    if len(vectors) != len(texts) or any(len(v) != EMBEDDING_DIM for v in vectors):
        raise RuntimeError(f"임베딩 결과가 이상합니다. (기대: {len(texts)}개 × {EMBEDDING_DIM}차원)")
    return vectors


def load_reference_texts() -> dict[str, str]:
    """companies.json에서 회사 이름 → reference_text. (DB에는 이 칸이 없어서 파일에서 읽습니다)"""
    data = json.loads(COMPANIES_PATH.read_text(encoding="utf-8"))
    return {c["name"]: c.get("reference_text", "") for c in data["companies"]}


def build(only_name: str | None = None, client=None) -> dict[str, int]:
    """회사 이름 → 저장한 조각 수."""
    references = load_reference_texts()
    result = {}
    with session_scope() as session:
        query = select(Company).options(selectinload(Company.criteria)).where(Company.is_sample.is_(False))
        if only_name:
            query = query.where(Company.name == only_name)
        companies = session.scalars(query.order_by(Company.id)).all()
        if only_name and not companies:
            raise ValueError(f"'{only_name}' 회사를 찾을 수 없습니다.")

        for company in companies:
            chunks = make_chunks(company, references.get(company.name, ""))
            if not chunks:
                continue
            vectors = embed([c["content"] for c in chunks], client)
            session.execute(delete(TalentChunk).where(TalentChunk.company_id == company.id))   # 예전 조각 지우기
            for no, (chunk, vector) in enumerate(zip(chunks, vectors), start=1):
                session.add(TalentChunk(company_id=company.id, chunk_no=no, embedding=vector, **chunk))
            result[company.name] = len(chunks)
            print(f"  {company.name}: 조각 {len(chunks)}개")
    return result


def main() -> int:
    only_name = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        print(f"임베딩 모델: {EMBEDDING_MODEL} ({EMBEDDING_DIM}차원)")
        result = build(only_name)
        print(f"완료: 회사 {len(result)}곳, 조각 {sum(result.values())}개 저장")
        return 0
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        print(f"실패: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
