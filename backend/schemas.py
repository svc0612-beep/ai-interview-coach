"""요청 본문(JSON) 검사용 Pydantic 모델."""
from pydantic import BaseModel, Field

from backend.config import MAX_ANSWER_CHARS


class StartSessionRequest(BaseModel):
    company_id: int = Field(ge=1)


class AnswerRequest(BaseModel):
    answer_text: str = Field(min_length=10, max_length=MAX_ANSWER_CHARS)
    # 마이크로 답했을 때만 채웁니다. 둘 다 없으면 텍스트 답변으로 봅니다.
    spoken_text: str | None = Field(default=None, max_length=MAX_ANSWER_CHARS * 2)  # 고치기 전 받아쓴 원문
    speech_seconds: float | None = Field(default=None, gt=0, le=300)               # 말한 시간(초), 최대 5분


class FollowUpRequest(BaseModel):
    question_text: str = Field(min_length=1, max_length=500)


class SpellCheckRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_ANSWER_CHARS)
