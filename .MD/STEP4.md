# 4단계: 저장소 (interview_repo.py)

DB를 읽고 쓰는 함수만 모아 둔 파일입니다. LLM도, API도 아직 없습니다.
V5에서 repositories.py가 하던 역할과 같습니다.

## 넣을 파일
```text
interview_coach/
├─ backend/
│  └─ interview_repo.py   ← 새 파일
└─ scripts/
   ├─ __init__.py         ← 빈 파일
   └─ check_repo.py       ← 확인용 스크립트
```

## 함수 목록
| 함수 | 하는 일 | learner_id로 거르나? |
|---|---|---|
| `list_companies()` | 회사 목록 | 아니오 (회사는 모두에게 공개) |
| `get_company(company_id)` | 회사 + 인재상 목록 | 아니오 |
| `create_session(learner_id, company_id, questions)` | 면접 1회와 질문들을 한 번에 저장 | 저장할 때 learner_id를 넣음 |
| `list_sessions(learner_id)` | 내 면접 목록 (최신순) | **예** |
| `get_session(learner_id, session_id)` | 질문, 답변, 피드백까지 한 번에 | **예**, 남의 것이면 NotFound |
| `get_question_context(learner_id, question_id)` | 피드백에 필요한 질문 + 인재상 (5단계에서 씀) | **예** |
| `save_answer(learner_id, question_id, text, feedback)` | 답변 저장, attempt_no 자동 증가 | **예** |

## 코드에서 볼 부분
- **소유권 검사 `_owned_question()`**: 질문 테이블에는 learner_id가 없습니다. 그래서 `interview_sessions`와 JOIN해서 "이 질문이 속한 면접의 주인이 나인가"를 확인합니다. 아니면 `NotFound`를 냅니다. 6단계에서 이 예외를 HTTP 404로 바꿉니다.
  - 왜 403(권한 없음)이 아니라 404일까요? 403이면 "그 번호의 기록은 있다"는 걸 알려 주게 됩니다. 404는 있는지 없는지조차 알려 주지 않습니다.
- **`with session_scope() as session:`**: with 블록이 끝나면 자동으로 commit, 오류가 나면 rollback 됩니다. (1단계 db.py)
- **`session.flush()`**: commit 전에 INSERT를 먼저 보내서 자동 생성된 `id`를 받아 옵니다.
- **`selectinload(...)`**: 세션을 열 때 질문, 인재상, 답변을 미리 한꺼번에 불러옵니다. 이게 없으면 질문 수만큼 SELECT가 따로 나가는 "N+1 문제"가 생깁니다.
- **`func.max(InterviewAnswer.attempt_no)`**: 지금까지 몇 번 답했는지 찾아서 +1 합니다. 다시 답하기를 이렇게 구분합니다.
- **`_criterion_dict()`, `_answer_dict()`**: ORM 객체를 dict로 바꿉니다. with 블록 밖(세션이 닫힌 뒤)에서는 ORM 객체의 연결된 값을 못 읽을 수 있어서, 블록 안에서 dict로 바꿔 돌려줍니다.

## 직접 해 볼 것
```powershell
cd C:\Users\svc06\OneDrive\Desktop\interview_coach
.\.venv\Scripts\Activate.ps1
python -m scripts.check_repo
```
uvicorn 서버는 켜 둬도, 꺼도 상관없습니다. (API를 거치지 않고 함수를 직접 부릅니다)

## 확인 (끝났다는 기준)
```text
[1] 회사: ['한빛모빌리티', '누리페이', '그린푸드랩', '별빛게임즈', '다온헬스케어']
[2] 한빛모빌리티 인재상: ['도전', '협업', '고객 중심', '안전 책임감']
[3] 새 면접 session_id = 1
[4] 답변 저장: attempt_no=1
[4] 답변 저장: attempt_no=2
[5] 질문 수: 4 / 첫 질문의 답변 수: 2
[6] 내 면접 목록: [1]
[7] learner 2의 면접 목록: []
[8] ✅ learner 2 세션 열기 막힘: 면접 기록이 없거나 내 기록이 아닙니다.
[8] ✅ learner 2 답변 저장 막힘: 질문이 없거나 내 기록이 아닙니다.
```
- `[8]` 두 줄이 모두 ✅ 이면 성공입니다. ❌가 나오면 소유권 검사가 안 되는 것이니 알려 주세요.
- 스크립트를 다시 실행하면 session_id가 2, 3...으로 늘어납니다. 연습용 기록이 쌓이는 것이니 괜찮습니다.

## 스스로 해 볼 만한 것 (선택)
`check_repo.py`의 `OTHER_ID = 2`를 `OTHER_ID = 1`로 바꿔 실행해 보세요. `[8]`이 ❌로 바뀌는 걸 보면 소유권 검사가 무엇을 막는지 이해가 됩니다. 확인 후 다시 2로 돌려 놓으세요.

결과를 알려 주시면 5단계(LLM 서비스: 인재상 기반 질문 만들기 + 항목별 피드백)를 드릴게요.
