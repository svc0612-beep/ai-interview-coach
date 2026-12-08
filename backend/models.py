"""면접 코치 ORM 모델 (테이블 7개).

V5의 learners 테이블은 그대로 두고, 면접 코치용 사용자 테이블은
coach_learners라는 새 이름으로 만듭니다. (기존 테이블에 ALTER를 하지 않기 위해)

관계:
  companies 1 : N talent_criteria
  companies 1 : N talent_chunks (RAG용 원문 조각 + 임베딩)
  coach_learners 1 : N interview_sessions 1 : N interview_questions 1 : N interview_answers
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.types import UserDefinedType
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.config import EMBEDDING_DIM
from backend.db import Base


class Vector(UserDefinedType):
    """MariaDB 11.7+의 VECTOR(n) 컬럼 타입.

    파이썬에서는 숫자 리스트 [0.1, -0.2, ...] 로 다루고,
    DB에 넣을 때는 '[0.1,-0.2,...]' 글자로 바꾼 뒤 VEC_FromText()로 감싸서 보냅니다.
      INSERT ... VALUES (VEC_FromText('[0.1,-0.2,...]'))
    """
    cache_ok = True

    def __init__(self, dim: int):
        self.dim = dim

    def get_col_spec(self, **kw):
        return f"VECTOR({self.dim})"          # CREATE TABLE에 들어갈 타입 이름

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            return "[" + ",".join(f"{float(x):.7g}" for x in value) + "]"   # 리스트 → 글자
        return process

    def bind_expression(self, bindvalue):
        return func.VEC_FromText(bindvalue, type_=self)                  # 글자 → VECTOR


class CoachLearner(Base):
    """로그인 없는 사용자. 접근 코드 원문은 저장하지 않고 SHA-256 해시만 저장합니다."""
    __tablename__ = "coach_learners"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    access_code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    nickname: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    industry: Mapped[str] = mapped_column(String(50))
    # True면 실제 회사가 아닌 연습용 예시 데이터입니다. 화면에 "예시"라고 표시합니다.
    is_sample: Mapped[bool] = mapped_column(default=False)

    criteria: Mapped[list["TalentCriterion"]] = relationship(
        back_populates="company", order_by="TalentCriterion.order_no"
    )


class TalentCriterion(Base):
    """인재상 항목 1개 = 1행. 출처 URL과 수집일을 꼭 함께 저장합니다."""
    __tablename__ = "talent_criteria"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", name="fk_criterion_company"))
    order_no: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(String(500))
    collected_at: Mapped[str] = mapped_column(String(10))  # 'YYYY-MM-DD'

    company: Mapped[Company] = relationship(back_populates="criteria")


class InterviewSession(Base):
    """한 번의 모의면접."""
    __tablename__ = "interview_sessions"
    __table_args__ = (
        Index("idx_session_learner", "learner_id", "id"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("coach_learners.id", name="fk_session_learner"))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", name="fk_session_company"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))

    company: Mapped[Company] = relationship()
    questions: Mapped[list["InterviewQuestion"]] = relationship(
        back_populates="session", order_by="InterviewQuestion.order_no"
    )


class InterviewQuestion(Base):
    """인재상 항목마다 질문 1개. 꼬리질문도 같은 테이블에 저장하고 parent_question_id로 이어 줍니다."""
    __tablename__ = "interview_questions"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("interview_sessions.id", name="fk_question_session"))
    criterion_id: Mapped[int] = mapped_column(ForeignKey("talent_criteria.id", name="fk_question_criterion"))
    order_no: Mapped[int] = mapped_column(Integer)
    question_text: Mapped[str] = mapped_column(Text)
    # 꼬리질문이면 "어느 질문에서 나온 꼬리질문인지", 본 질문이면 NULL (STEP 18에서 ALTER로 추가)
    parent_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("interview_questions.id", name="fk_question_parent"), nullable=True, default=None
    )

    session: Mapped[InterviewSession] = relationship(back_populates="questions")
    criterion: Mapped[TalentCriterion] = relationship()
    answers: Mapped[list["InterviewAnswer"]] = relationship(
        back_populates="question", order_by="InterviewAnswer.attempt_no"
    )


class InterviewAnswer(Base):
    """답변 1회 + 피드백 결과(JSON). 같은 질문에 다시 답하면 attempt_no가 1, 2, 3... 으로 늘어납니다."""
    __tablename__ = "interview_answers"
    __table_args__ = (
        Index("idx_answer_question", "question_id", "attempt_no"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("interview_questions.id", name="fk_answer_question"))
    attempt_no: Mapped[int] = mapped_column(Integer)
    answer_text: Mapped[str] = mapped_column(Text)
    # {"criteria": [{criterion_id, name, verdict, quote, advice}, ...], "rewritten_answer": "..."}
    feedback: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))

    question: Mapped[InterviewQuestion] = relationship(back_populates="answers")


class TalentChunk(Base):
    """RAG용 원문 조각 1개 = 1행. 문장(content)과 그 문장의 임베딩(embedding)을 함께 저장합니다.

    조각은 python -m backend.build_chunks 가 회사마다 지우고 다시 만듭니다.
    """
    __tablename__ = "talent_chunks"
    __table_args__ = (
        Index("idx_chunk_company", "company_id"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", name="fk_chunk_company"))
    chunk_no: Mapped[int] = mapped_column(Integer)
    # criterion(인재상 항목) / reference(참고글)
    kind: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(500))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
