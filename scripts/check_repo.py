"""4단계 확인용 스크립트. 실행: python -m scripts.check_repo

LLM 없이 저장소(interview_repo.py) 함수만 직접 불러 봅니다.
질문과 피드백은 가짜 값을 넣습니다. (진짜는 5단계에서 LLM이 만듭니다)
주의: 실행할 때마다 DB에 연습용 면접 1건이 추가됩니다.
"""
from backend import interview_repo as repo

MY_ID = 1      # 3단계에서 만든 learner 1
OTHER_ID = 2   # 3단계에서 만든 learner 2

# 1) 회사 목록과 인재상
companies = repo.list_companies()
print("[1] 회사:", [c["name"] for c in companies])
company = repo.get_company(companies[0]["id"])
print("[2]", company["name"], "인재상:", [c["name"] for c in company["criteria"]])

# 2) 면접 시작: 인재상마다 가짜 질문 1개
fake_questions = [
    {"criterion_id": c["id"], "question_text": f"(가짜 질문) {c['name']}을 보여 준 경험은?"}
    for c in company["criteria"]
]
session_id = repo.create_session(MY_ID, company["id"], fake_questions)
print("[3] 새 면접 session_id =", session_id)

# 3) 첫 번째 질문에 두 번 답하기 (다시 답하기)
detail = repo.get_session(MY_ID, session_id)
question_id = detail["questions"][0]["question_id"]
fake_feedback = {"criteria": [], "rewritten_answer": "(가짜 피드백)"}
for text in ["첫 번째 답변입니다.", "두 번째 답변입니다."]:
    saved = repo.save_answer(MY_ID, question_id, text, fake_feedback)
    print(f"[4] 답변 저장: attempt_no={saved['attempt_no']}")

# 4) 다시 열어 보기
detail = repo.get_session(MY_ID, session_id)
print("[5] 질문 수:", len(detail["questions"]),
      "/ 첫 질문의 답변 수:", len(detail["questions"][0]["answers"]))
print("[6] 내 면접 목록:", [s["session_id"] for s in repo.list_sessions(MY_ID)])

# 5) 다른 사람(learner 2)은 내 기록을 못 봐야 함
print("[7] learner 2의 면접 목록:", repo.list_sessions(OTHER_ID))
for name, func in [
    ("세션 열기", lambda: repo.get_session(OTHER_ID, session_id)),
    ("답변 저장", lambda: repo.save_answer(OTHER_ID, question_id, "남의 질문에 답하기", fake_feedback)),
]:
    try:
        func()
        print(f"[8] ❌ learner 2가 {name}에 성공함 (버그!)")
    except repo.NotFound as exc:
        print(f"[8] ✅ learner 2 {name} 막힘: {exc}")
