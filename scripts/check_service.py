"""5단계 확인용 스크립트. 실행: python -m scripts.check_service

실제 OpenAI API를 2번 부릅니다. (질문 만들기 1번 + 피드백 1번, 비용은 몇 원 수준)
DB에는 아무것도 저장하지 않습니다. 회사 정보만 읽습니다.
"""
import json

from backend import interview_repo as repo
from backend import interview_service as service

# ---------- (1) 서버 검사 함수만 먼저: LLM 없이 ----------
print("=== (1) check_feedback: LLM이 지어낸 인용문을 버리는지 ===")
criteria = [{"id": 1, "name": "도전"}, {"id": 2, "name": "협업"}]
answer = "동아리에서 처음 앱을 만들었습니다. 세 번 실패했지만 출시했습니다."
fake_llm_result = {
    "criteria": [
        {"criterion_id": 1, "verdict": "strong", "quote": "세 번 실패했지만 출시했습니다.", "advice": ""},
        {"criterion_id": 2, "verdict": "strong", "quote": "팀원 5명을 이끌었습니다.", "advice": ""},
    ],
    "rewritten_answer": "",
}
for item in service.check_feedback(fake_llm_result, answer, criteria, target_criterion_id=1)["criteria"]:
    print(f"  {item['name']}: {item['verdict']}  quote={item['quote']!r}")
# 기대: 도전은 strong 유지 / 협업은 답변에 없는 문장이라 quote='' 이고 needs_work로 낮아짐

# ---------- (2) 진짜 LLM: 질문 만들기 ----------
company = repo.get_company(repo.list_companies()[0]["id"])
print(f"\n=== (2) {company['name']} 인재상 기반 질문 (OpenAI 호출) ===")
questions = service.generate_questions(company)
names = {c["id"]: c["name"] for c in company["criteria"]}
for q in questions:
    print(f"  [{names[q['criterion_id']]}] {q['question_text']}")

# ---------- (3) 진짜 LLM: 피드백 + 고쳐 쓴 답변 ----------
print("\n=== (3) 첫 질문에 대한 샘플 답변 피드백 (OpenAI 호출) ===")
sample_answer = (
    "대학 동아리에서 처음으로 배달 앱 프로젝트의 백엔드를 맡았습니다. "
    "FastAPI를 한 번도 써 본 적이 없었지만 먼저 하겠다고 손을 들었습니다. "
    "첫 배포 때 서버가 계속 죽어서 팀원들과 밤새 로그를 같이 봤고, 결국 DB 연결 설정 문제를 찾아 고쳤습니다."
)
context = {
    "question_text": questions[0]["question_text"],
    "target_criterion_id": questions[0]["criterion_id"],
    "criteria": company["criteria"],
}
feedback = service.make_feedback(context, sample_answer)
print(json.dumps(feedback, ensure_ascii=False, indent=2))
