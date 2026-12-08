# 3단계: 접근 코드 (로그인 없이 내 기록만 보기)

## 넣을 파일
```text
interview_coach/
└─ backend/
   ├─ access.py   ← 새 파일: 코드 발급, 해시, current_learner 의존성, API 2개
   └─ main.py     ← 새 파일: FastAPI 앱 (지금은 access API만 연결)
```

## 어떻게 동작하나요
```text
첫 방문   POST /api/access/new
          서버: 무작위 코드 생성 → SHA-256 해시만 coach_learners에 저장 → 코드 원문은 응답으로 한 번만 돌려줌

매 요청   요청 헤더  X-Access-Code: <코드>
          서버: 코드를 해시 → coach_learners에서 같은 해시 찾기 → learner_id
                없거나 틀리면 401
```
코드 원문은 DB 어디에도 없습니다. DB가 새어 나가도 해시만으로는 코드를 알아낼 수 없습니다.
대신 사용자가 코드를 잃으면 복구할 방법도 없습니다. (이메일/비밀번호가 없으니까요)

## 코드에서 볼 부분
- **`secrets.token_urlsafe(32)`**: 추측할 수 없는 무작위 문자열(약 43글자)을 만듭니다. `random` 모듈은 보안용이 아니므로 쓰지 않습니다.
- **`hashlib.sha256(...).hexdigest()`**: 항상 64글자의 해시가 나옵니다. 같은 코드는 항상 같은 해시가 되므로 DB에서 찾을 수 있습니다.
- **`current_learner(x_access_code: str | None = Header(default=None))`**: FastAPI가 요청 헤더 `X-Access-Code`를 이 변수에 넣어 줍니다. (밑줄 `_`은 헤더 이름의 하이픈 `-`으로 자동 변환)
- **`Depends(current_learner)`**: API 함수에 `learner_id: int = Depends(current_learner)`라고 쓰면, FastAPI가 API를 실행하기 전에 이 함수를 먼저 실행해 learner_id를 넣어 줍니다. 4~6단계의 모든 면접 API가 이걸 씁니다. V5에서는 화면이 learner_id를 직접 보냈는데, 이제는 서버가 코드로 찾기 때문에 남의 id를 넣어 볼 수 없습니다.

## 직접 해 볼 것
```powershell
cd C:\Users\svc06\OneDrive\Desktop\interview_coach
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --port 9100
```
브라우저에서 http://127.0.0.1:9100/docs 를 열면 Swagger 화면이 나옵니다.

1. **POST /api/access/new** → Try it out → Execute. 응답의 `access_code` 값을 복사해 두세요.
2. **GET /api/access/me** → Try it out → `x-access-code` 칸에 복사한 코드를 붙여 넣고 Execute.

## 확인 (끝났다는 기준)
| 해 보기 | 기대 결과 |
|---|---|
| /me 에 코드 없이 Execute | 401 `접근 코드가 없습니다.` |
| /me 에 아무 글자(예: abc) | 401 `접근 코드가 올바르지 않습니다.` |
| /me 에 받은 코드 | 200 `{"valid": true, "learner_id": 1}` |
| /new 를 한 번 더 실행 후 그 코드로 /me | `learner_id`가 2 |

그리고 DB에 원문이 아닌 해시만 있는지 확인해 보세요. (서버는 켜 둔 채 새 PowerShell 창에서)
```powershell
python -c "from sqlalchemy import select; from backend.db import SessionLocal; from backend.models import CoachLearner as L; print(SessionLocal().execute(select(L.id, L.access_code_hash)).all())"
```
64글자 해시가 보이고, 복사해 둔 코드 원문과는 전혀 다르게 생겼으면 성공입니다.

결과를 알려 주시면 4단계(저장소: 회사 조회, 면접/답변 저장, 남의 기록은 404)를 드릴게요.
