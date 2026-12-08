"""로그인 없는 접근 코드.

- 첫 방문: 무작위 코드를 만들어 원문은 화면에만 한 번 돌려주고, DB에는 SHA-256 해시만 저장합니다.
- 매 요청: 화면이 X-Access-Code 헤더로 코드를 보내면, 해시해서 coach_learners에서 learner_id를 찾습니다.
- 코드를 잃으면 복구할 수 없습니다. (이메일/비밀번호가 없으므로)
"""
import hashlib
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select

from backend.db import session_scope
from backend.models import CoachLearner

router = APIRouter(prefix="/api/access", tags=["access"])


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def create_learner() -> str:
    """새 사용자를 만들고 코드 원문을 돌려줍니다. 원문은 어디에도 저장하지 않습니다."""
    code = secrets.token_urlsafe(32)  # 약 43글자, 추측이 사실상 불가능한 길이
    with session_scope() as session:
        session.add(CoachLearner(access_code_hash=hash_code(code)))
    return code


def find_learner_id(code: str) -> int | None:
    with session_scope() as session:
        return session.scalar(
            select(CoachLearner.id).where(CoachLearner.access_code_hash == hash_code(code))
        )


def current_learner(x_access_code: str | None = Header(default=None)) -> int:
    """FastAPI 의존성: 헤더의 코드로 learner_id를 찾습니다. 없거나 틀리면 401."""
    if not x_access_code:
        raise HTTPException(status_code=401, detail="접근 코드가 없습니다.")
    learner_id = find_learner_id(x_access_code)
    if learner_id is None:
        raise HTTPException(status_code=401, detail="접근 코드가 올바르지 않습니다.")
    return learner_id


# ---------- API 2개 ----------

@router.post("/new")
def new_access_code():
    """접근 코드 발급. 원문은 이 응답에서만 볼 수 있습니다."""
    return {"access_code": create_learner()}


@router.get("/me")
def me(learner_id: int = Depends(current_learner)):
    """코드가 유효한지 확인합니다. (코드가 틀리면 current_learner가 401을 냅니다)"""
    return {"valid": True, "learner_id": learner_id}
