"""7단계 문제 확인용. 실행: python -m scripts.check_session 3

LLM은 부르지 않습니다. DB만 읽습니다.
면접(session) 하나의 질문, 인재상, 저장된 피드백이 어느 회사 것인지 출력합니다.
"""
import sys

from sqlalchemy import select

from backend import interview_repo as repo
from backend.db import SessionLocal
from backend.models import InterviewAnswer, InterviewQuestion, InterviewSession

session_id = int(sys.argv[1]) if len(sys.argv) > 1 else 3

with SessionLocal() as db:
    interview = db.get(InterviewSession, session_id)
    if interview is None:
        sys.exit(f"session {session_id} 없음")
    print(f"session {session_id}: learner_id={interview.learner_id}, 회사={interview.company.name}")

    questions = db.scalars(select(InterviewQuestion).where(InterviewQuestion.session_id == session_id)
                           .order_by(InterviewQuestion.order_no)).all()
    for q in questions:
        print(f"  Q{q.order_no} question_id={q.id} criterion_id={q.criterion_id} "
              f"인재상={q.criterion.name} (회사: {q.criterion.company.name})")
        answers = db.scalars(select(InterviewAnswer).where(InterviewAnswer.question_id == q.id)).all()
        for a in answers:
            names = [c["name"] for c in a.feedback.get("criteria", [])]
            print(f"     답변 {a.attempt_no}차 answer_id={a.id} 피드백 항목={names}")

    # 피드백을 만들 때 LLM에게 넘기는 인재상 목록을 그대로 출력 (첫 질문 기준)
    if questions:
        context = repo.get_question_context(interview.learner_id, questions[0].id)
        print("  get_question_context(Q1) 인재상 =", [c["name"] for c in context["criteria"]])
