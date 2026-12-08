"""면접 코치 API 11개: /api/interview/*

모든 API는 Depends(current_learner)로 X-Access-Code 헤더를 확인하고,
그 사람의 데이터만 다룹니다. 오류 → HTTP 상태 코드 변환은 main.py에서 한꺼번에 합니다.
"""
from fastapi import APIRouter, Depends

from backend import interview_repo as repo
from backend import answer_check
from backend import interview_service as service
from backend import rag_search
from backend.access import current_learner
from backend.schemas import AnswerRequest, FollowUpRequest, SpellCheckRequest, StartSessionRequest

router = APIRouter(prefix="/api/interview", tags=["interview"])


@router.get("/companies")
def companies(learner_id: int = Depends(current_learner)):
    """회사 목록"""
    return {"items": repo.list_companies()}


@router.get("/companies/{company_id}")
def company_detail(company_id: int, learner_id: int = Depends(current_learner)):
    """회사 + 인재상 (출처, 수집일 포함)"""
    return repo.get_company(company_id)


@router.get("/companies/{company_id}/references")
def company_references(company_id: int, learner_id: int = Depends(current_learner)):
    """질문 만들 때 참고한 회사 자료(RAG 참고글 조각). 화면에 근거로 보여 줄 때 씁니다."""
    repo.get_company(company_id)                  # 없는 회사면 404
    return {"items": repo.list_reference_chunks(company_id)}


@router.post("/sessions")
def start_session(body: StartSessionRequest, learner_id: int = Depends(current_learner)):
    """면접 시작: 인재상 항목마다 질문을 만들어 저장하고, 전체 세션을 돌려줍니다."""
    company = repo.get_company(body.company_id)
    # RAG: 인재상 항목 외의 참고글(행동 원칙, 미션 등)을 찾아 질문에 활용
    query = f"{company['name']} 인재상: " + ", ".join(c["name"] for c in company["criteria"])
    # 참고글은 모두 이 회사 자료라서 거리로 거르지 않습니다. (max_distance=None)
    references = rag_search.safe_search(company["id"], query, k=3, kind="reference", max_distance=None)
    print(f"[RAG] 질문용 참고 자료 {len(references)}개", [f"{r['distance']:.3f} {r['content'][:30]}" for r in references])
    questions = service.generate_questions(company, references=references)
    session_id = repo.create_session(learner_id, body.company_id, questions)
    return repo.get_session(learner_id, session_id)


@router.get("/sessions")
def my_sessions(learner_id: int = Depends(current_learner)):
    """내 면접 목록"""
    return {"items": repo.list_sessions(learner_id)}


@router.get("/readiness")
def readiness(learner_id: int = Depends(current_learner)):
    """회사별 준비도. LLM 없이 DB 집계만 합니다."""
    return {"items": repo.get_readiness(learner_id)}


@router.get("/sessions/{session_id}")
def session_detail(session_id: int, learner_id: int = Depends(current_learner)):
    """질문, 답변, 피드백 복원"""
    return repo.get_session(learner_id, session_id)


@router.post("/questions/{question_id}/regenerate")
def regenerate_question(question_id: int, learner_id: int = Depends(current_learner)):
    """같은 인재상 항목으로 새 질문 만들기. 답변이 달린 질문이면 예전 기록은 남기고 새 질문을 추가합니다."""
    ctx = repo.get_regenerate_context(learner_id, question_id)   # 남의 질문이면 여기서 404
    company = ctx["company"]
    query = f"{company['name']} 인재상: " + ", ".join(c["name"] for c in company["criteria"])
    references = rag_search.safe_search(company["id"], query, k=3, kind="reference", max_distance=None)
    new_text = service.regenerate_question(company, ctx["criterion_id"], ctx["previous_questions"],
                                           references=references)
    session_id = repo.replace_or_add_question(learner_id, question_id, new_text)
    return repo.get_session(learner_id, session_id)


@router.post("/questions/{question_id}/follow-ups")
def create_follow_up(question_id: int, body: FollowUpRequest, learner_id: int = Depends(current_learner)):
    """피드백의 꼬리질문을 '답할 질문'으로 만들기. LLM을 부르지 않습니다."""
    new_id = repo.create_follow_up(learner_id, question_id, body.question_text)
    return {"question_id": new_id}


@router.post("/questions/{question_id}/answers")
def submit_answer(question_id: int, body: AnswerRequest, learner_id: int = Depends(current_learner)):
    """답변 제출 → 항목별 피드백 + 고쳐 쓴 답변"""
    answer_text = body.answer_text.strip()
    context = repo.get_question_context(learner_id, question_id)  # 남의 질문이면 여기서 404
    # RAG: 질문 + 답변과 뜻이 가까운 회사 원문 조각을 찾아 피드백 근거로 사용
    references = rag_search.safe_search(context["company_id"], f"{context['question_text']}\n{answer_text}", k=3)
    print(f"[RAG] 피드백용 참고 자료 {len(references)}개", [f"{r['distance']:.3f} {r['content'][:30]}" for r in references])
    feedback = service.make_feedback(context, answer_text, references=references)
    if body.spoken_text and body.spoken_text.strip():
        # 마이크 답변이면 말하기 피드백을 더합니다. feedback이 JSON 컬럼이라 DB 구조는 그대로입니다.
        feedback["speech"] = answer_check.make_speech_feedback(body.spoken_text.strip(), body.speech_seconds)
    return repo.save_answer(learner_id, question_id, answer_text, feedback)


@router.post("/spellcheck")
def spellcheck(body: SpellCheckRequest, learner_id: int = Depends(current_learner)):
    """맞춤법 검사: 틀린 곳 목록 + 서버가 고친 글. DB에는 저장하지 않습니다."""
    return answer_check.check_spelling(body.text)

