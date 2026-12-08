"""면접 코치 DB 조회/저장 (SQLAlchemy ORM).

모든 세션/질문 조회는 learner_id로 거릅니다.
남의 session_id, question_id를 넣으면 NotFound를 내고, API에서 404로 바꿉니다.
(V5 repositories.py의 _assert_owner 패턴)
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.db import session_scope
from backend.models import (
    Company, InterviewAnswer, InterviewQuestion, InterviewSession, TalentChunk, TalentCriterion,
)


class NotFound(Exception):
    pass


# ---------- 공통 변환 함수 (ORM 객체 -> dict) ----------

def _criterion_dict(c: TalentCriterion) -> dict:
    return {
        "id": c.id, "name": c.name, "description": c.description,
        "source_url": c.source_url, "collected_at": c.collected_at,
    }


def _answer_dict(a: InterviewAnswer) -> dict:
    return {
        "answer_id": a.id, "attempt_no": a.attempt_no, "answer_text": a.answer_text,
        "feedback": a.feedback, "created_at": a.created_at.isoformat() if a.created_at else None,
    }


# ---------- 회사 / 인재상 ----------

def list_companies() -> list[dict]:
    with session_scope() as session:
        # 예전 연습용 예시 회사(is_sample=True)는 목록에서 숨깁니다.
        # DB에서 지우지 않으므로, 예시 회사로 했던 지난 면접 기록은 그대로 볼 수 있습니다.
        rows = session.scalars(
            select(Company).where(Company.is_sample.is_(False)).order_by(Company.id)
        ).all()
        return [{"id": c.id, "name": c.name, "industry": c.industry, "is_sample": c.is_sample}
                for c in rows]


def get_company(company_id: int) -> dict:
    with session_scope() as session:
        company = session.scalar(
            select(Company).options(selectinload(Company.criteria)).where(Company.id == company_id)
        )
        if company is None:
            raise NotFound("회사를 찾을 수 없습니다.")
        return {
            "id": company.id, "name": company.name, "industry": company.industry,
            "is_sample": company.is_sample,
            "criteria": [_criterion_dict(c) for c in company.criteria],
        }


def list_reference_chunks(company_id: int, limit: int = 3) -> list[dict]:
    """질문 만들 때 쓰는 회사 참고글(kind='reference') 조각. 화면에 근거로 보여 주기 위한 것.
    질문용 RAG도 이 회사의 참고글을 최대 3개 가져오므로, 조각이 3개 이하인 지금은 같은 자료입니다.
    """
    with session_scope() as session:
        rows = session.execute(
            select(TalentChunk.content, TalentChunk.source)
            .where(TalentChunk.company_id == company_id, TalentChunk.kind == "reference")
            .order_by(TalentChunk.chunk_no).limit(limit)
        ).all()
        return [{"content": r.content, "source": r.source} for r in rows]


# ---------- 면접 세션 ----------

def create_session(learner_id: int, company_id: int, questions: list[dict]) -> int:
    """세션 1개와 질문들을 한 트랜잭션으로 저장합니다.
    questions: [{"criterion_id": 1, "question_text": "..."}, ...]
    """
    with session_scope() as session:
        interview = InterviewSession(learner_id=learner_id, company_id=company_id)
        for order_no, q in enumerate(questions, start=1):
            interview.questions.append(InterviewQuestion(
                criterion_id=q["criterion_id"], order_no=order_no, question_text=q["question_text"],
            ))
        session.add(interview)
        session.flush()  # INSERT 후 자동 생성된 id 확인
        return interview.id


def list_sessions(learner_id: int) -> list[dict]:
    """내 면접 목록 (최신순)."""
    with session_scope() as session:
        rows = session.execute(
            select(InterviewSession.id, InterviewSession.created_at, Company.name)
            .join(Company, Company.id == InterviewSession.company_id)
            .where(InterviewSession.learner_id == learner_id)
            .order_by(InterviewSession.id.desc())
        ).all()
        return [{"session_id": r.id, "company_name": r.name,
                 "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]


def get_session(learner_id: int, session_id: int) -> dict:
    """질문, 답변, 피드백까지 한 번에 복원합니다. 내 세션이 아니면 NotFound."""
    with session_scope() as session:
        interview = session.scalar(
            select(InterviewSession)
            .options(
                selectinload(InterviewSession.company),
                selectinload(InterviewSession.questions).selectinload(InterviewQuestion.criterion),
                selectinload(InterviewSession.questions).selectinload(InterviewQuestion.answers),
            )
            .where(InterviewSession.id == session_id, InterviewSession.learner_id == learner_id)
        )
        if interview is None:
            raise NotFound("면접 기록이 없거나 내 기록이 아닙니다.")
        return {
            "session_id": interview.id,
            "company": {"id": interview.company.id, "name": interview.company.name,
                        "is_sample": interview.company.is_sample},
            "questions": [
                {
                    "question_id": q.id, "order_no": q.order_no, "question_text": q.question_text,
                    "parent_question_id": q.parent_question_id,
                    "criterion": _criterion_dict(q.criterion),
                    "answers": [_answer_dict(a) for a in q.answers],
                }
                for q in interview.questions
            ],
        }


# ---------- 질문 / 답변 ----------

def _owned_question(session: Session, learner_id: int, question_id: int) -> InterviewQuestion:
    """내 세션의 질문인지 확인합니다. (소유권 검사)"""
    question = session.scalar(
        select(InterviewQuestion)
        .join(InterviewSession, InterviewSession.id == InterviewQuestion.session_id)
        .where(InterviewQuestion.id == question_id, InterviewSession.learner_id == learner_id)
    )
    if question is None:
        raise NotFound("질문이 없거나 내 기록이 아닙니다.")
    return question


def get_question_context(learner_id: int, question_id: int) -> dict:
    """피드백에 필요한 정보: 질문, 목표 인재상, 그 회사의 전체 인재상."""
    with session_scope() as session:
        question = _owned_question(session, learner_id, question_id)
        company_id = question.criterion.company_id
        criteria = session.scalars(
            select(TalentCriterion).where(TalentCriterion.company_id == company_id)
            .order_by(TalentCriterion.order_no)
        ).all()
        # 꼬리질문이면 바로 앞 질문과 그 질문의 마지막 답변도 함께 줍니다. (앞뒤가 맞는지 보려고)
        parent = None
        if question.parent_question_id:
            parent_q = session.get(InterviewQuestion, question.parent_question_id)
            last = session.scalar(
                select(InterviewAnswer.answer_text).where(InterviewAnswer.question_id == parent_q.id)
                .order_by(InterviewAnswer.attempt_no.desc()).limit(1)
            )
            parent = {"question_text": parent_q.question_text, "answer_text": last or ""}
        return {
            "question_id": question.id,
            "parent": parent,
            "company_id": company_id,
            "question_text": question.question_text,
            "target_criterion_id": question.criterion_id,
            "criteria": [_criterion_dict(c) for c in criteria],
        }


def get_regenerate_context(learner_id: int, question_id: int) -> dict:
    """질문 다시 만들기에 필요한 정보: 회사, 이 질문의 인재상 항목, 이 면접에서 같은 항목으로 했던 질문들."""
    with session_scope() as session:
        question = _owned_question(session, learner_id, question_id)   # 남의 질문이면 NotFound
        if question.parent_question_id:                                 # LLM 부르기 전에 막기
            raise NotFound("꼬리질문은 다시 받을 수 없어요. 본 질문에서 눌러 주세요.")
        previous = session.scalars(
            select(InterviewQuestion.question_text).where(
                InterviewQuestion.session_id == question.session_id,
                InterviewQuestion.criterion_id == question.criterion_id,
                InterviewQuestion.parent_question_id.is_(None),        # 본 질문끼리만 비교
            )
        ).all()
        company_id = question.criterion.company_id
    company = get_company(company_id)
    return {
        "company": company,
        "criterion_id": question.criterion_id,
        "previous_questions": list(previous),
    }


MAX_FOLLOW_UP_DEPTH = 3   # 꼬리질문의 꼬리질문의 꼬리질문까지


def _depth(session: Session, question: InterviewQuestion) -> int:
    """본 질문 = 0, 꼬리질문 = 1, 그 꼬리질문 = 2 ..."""
    depth = 0
    while question.parent_question_id:
        question = session.get(InterviewQuestion, question.parent_question_id)
        depth += 1
    return depth


def create_follow_up(learner_id: int, question_id: int, follow_up_text: str) -> int:
    """피드백에 나온 꼬리질문을 '답할 수 있는 질문'으로 저장하고 그 id를 돌려줍니다.

    - 이 질문의 마지막 답변 피드백에 실제로 있는 꼬리질문만 허용합니다. (아무 글이나 질문으로 못 넣게)
    - 이미 만든 꼬리질문이면 새로 만들지 않고 그 id를 돌려줍니다. (버튼을 두 번 눌러도 중복 없음)
    """
    text = follow_up_text.strip()
    with session_scope() as session:
        parent = _owned_question(session, learner_id, question_id)      # 남의 질문이면 NotFound
        if _depth(session, parent) + 1 > MAX_FOLLOW_UP_DEPTH:
            raise NotFound(f"꼬리질문은 {MAX_FOLLOW_UP_DEPTH}단계까지만 이어갈 수 있어요.")
        last_feedback = session.scalar(
            select(InterviewAnswer.feedback).where(InterviewAnswer.question_id == parent.id)
            .order_by(InterviewAnswer.attempt_no.desc()).limit(1)
        )
        allowed = [str(q).strip() for q in (last_feedback or {}).get("follow_up_questions", [])]
        if text not in allowed:
            raise NotFound("이 질문의 마지막 피드백에 없는 꼬리질문입니다.")

        existing = session.scalar(
            select(InterviewQuestion.id).where(
                InterviewQuestion.parent_question_id == parent.id, InterviewQuestion.question_text == text
            )
        )
        if existing is not None:
            return existing
        child = InterviewQuestion(
            session_id=parent.session_id, criterion_id=parent.criterion_id,
            order_no=parent.order_no, question_text=text, parent_question_id=parent.id,
        )
        session.add(child)
        session.flush()
        return child.id


def replace_or_add_question(learner_id: int, question_id: int, new_text: str) -> int:
    """새 질문을 저장하고 session_id를 돌려줍니다.

    - 답변이 없는 질문: 글만 바꿉니다. (잃을 기록이 없음)
    - 답변이 있는 질문: 예전 질문과 답변/피드백은 그대로 두고, 같은 순번(order_no)으로 새 질문을 추가합니다.
      피드백은 "그 질문"에 대한 평가라서, 질문 글만 바꾸면 기록이 엉뚱해지기 때문입니다.
    """
    with session_scope() as session:
        question = _owned_question(session, learner_id, question_id)
        if question.parent_question_id:
            raise NotFound("꼬리질문은 다시 받을 수 없어요. 본 질문에서 눌러 주세요.")
        has_answers = session.scalar(
            select(func.count(InterviewAnswer.id)).where(InterviewAnswer.question_id == question.id)
        ) > 0
        if not has_answers:
            question.question_text = new_text
        else:
            session.add(InterviewQuestion(
                session_id=question.session_id, criterion_id=question.criterion_id,
                order_no=question.order_no, question_text=new_text,
            ))
        return question.session_id


def save_answer(learner_id: int, question_id: int, answer_text: str, feedback: dict) -> dict:
    with session_scope() as session:
        _owned_question(session, learner_id, question_id)  # 저장 직전에 한 번 더 소유권 확인
        last_no = session.scalar(
            select(func.max(InterviewAnswer.attempt_no)).where(InterviewAnswer.question_id == question_id)
        )
        answer = InterviewAnswer(
            question_id=question_id, attempt_no=(last_no or 0) + 1,
            answer_text=answer_text, feedback=feedback,
        )
        session.add(answer)
        session.flush()
        session.refresh(answer)  # created_at(DB 기본값) 읽어오기
        return _answer_dict(answer)


# ---------- 준비도 (STEP 19) ----------

def get_readiness(learner_id: int) -> list[dict]:
    """내가 연습한 회사별 준비도: 인재상 항목마다 '가장 최근 판정'을 모아 몇 개가 충분인지 셉니다.

    판정 기준: 그 항목을 목표로 한 질문(꼬리질문 포함)에 답한 것 중 가장 최근 답변의 목표 항목 판정.
    (다른 항목을 노린 질문에서 덤으로 받은 판정은 세지 않아요. 그 질문은 그 항목을 제대로 묻지 않았으니까요.)
    LLM은 쓰지 않습니다. 전부 DB 조회와 파이썬 계산이에요.
    """
    with session_scope() as session:
        # ① 회사별 요약: 답변 수, 마지막 연습 시각 (JOIN 3번 + GROUP BY)
        summary_rows = session.execute(
            select(
                Company.id, Company.name,
                func.count(InterviewAnswer.id).label("answer_count"),
                func.max(InterviewAnswer.created_at).label("last_at"),
            )
            .join(InterviewSession, InterviewSession.company_id == Company.id)
            .join(InterviewQuestion, InterviewQuestion.session_id == InterviewSession.id)
            .join(InterviewAnswer, InterviewAnswer.question_id == InterviewQuestion.id)
            .where(InterviewSession.learner_id == learner_id)
            .group_by(Company.id, Company.name)
            .order_by(func.max(InterviewAnswer.created_at).desc(), Company.id)
        ).all()
        if not summary_rows:
            return []
        company_ids = [r.id for r in summary_rows]

        # ② 그 회사들의 인재상 항목 전체 (아직 연습 안 한 항목도 보여 줘야 하니까)
        criteria = session.scalars(
            select(TalentCriterion).where(TalentCriterion.company_id.in_(company_ids))
            .order_by(TalentCriterion.company_id, TalentCriterion.order_no)
        ).all()

        # ③ 답변을 오래된 순으로 읽으면서 항목별 판정을 덮어쓰기 → 마지막에 남는 게 '가장 최근 판정'
        answer_rows = session.execute(
            select(InterviewQuestion.criterion_id, InterviewAnswer.feedback, InterviewAnswer.created_at)
            .join(InterviewQuestion, InterviewAnswer.question_id == InterviewQuestion.id)
            .join(InterviewSession, InterviewQuestion.session_id == InterviewSession.id)
            .where(InterviewSession.learner_id == learner_id, InterviewSession.company_id.in_(company_ids))
            .order_by(InterviewAnswer.created_at, InterviewAnswer.id)
        ).all()
        latest: dict[int, dict] = {}
        for criterion_id, feedback, created_at in answer_rows:
            # feedback은 JSON 컬럼 → 파이썬에서는 dict. 목표 항목의 판정만 꺼냅니다.
            for item in (feedback or {}).get("criteria", []):
                if item.get("criterion_id") == criterion_id:
                    latest[criterion_id] = {
                        "verdict": item.get("verdict"),
                        "last_at": created_at.isoformat() if created_at else None,
                    }

        result = []
        for row in summary_rows:
            items = [
                {"id": c.id, "name": c.name, **latest.get(c.id, {"verdict": None, "last_at": None})}
                for c in criteria if c.company_id == row.id
            ]
            strong = sum(1 for i in items if i["verdict"] == "strong")
            result.append({
                "company_id": row.id, "company_name": row.name,
                "answer_count": row.answer_count,
                "last_at": row.last_at.isoformat() if row.last_at else None,
                "strong_count": strong, "total": len(items),
                "criteria": items,
                "next_to_practice": _next_to_practice(items),
            })
        return result


def _next_to_practice(items: list[dict]) -> str | None:
    """다음에 연습할 항목 1개: 안 해 본 것 → 안 보임 → 보완 필요 순서. 다 충분이면 None."""
    for wanted in (None, "missing", "needs_work"):
        for item in items:
            if item["verdict"] == wanted:
                return item["name"]
    return None
