# 2단계: DB 모델 + 테이블 만들기

## 넣을 파일
```text
interview_coach/
└─ backend/
   ├─ models.py      ← 새 파일: 테이블 6개를 ORM 클래스로 정의
   └─ init_db.py     ← 새 파일: 테이블 생성 + companies.json 입력
```

## 테이블 6개와 관계
```text
companies 1 ── N talent_criteria            (회사 1곳에 인재상 여러 개)

coach_learners 1 ── N interview_sessions    (사용자 1명이 면접 여러 번)
interview_sessions 1 ── N interview_questions   (면접 1번에 질문 여러 개)
interview_questions 1 ── N interview_answers    (질문 1개에 답변 여러 번 = 다시 답하기)
```

| 테이블 | 하는 일 | 눈여겨볼 컬럼 |
|---|---|---|
| coach_learners | 로그인 없는 사용자 | `access_code_hash`: 접근 코드 원문이 아니라 SHA-256 해시(64글자)만 저장 |
| companies | 회사 | `is_sample`: 연습용 예시 회사인지 |
| talent_criteria | 인재상 항목 1개 = 1행 | `source_url`, `collected_at`: 출처와 수집일 |
| interview_sessions | 모의면접 1회 | `learner_id`: 누구의 면접인지 (모든 조회를 이걸로 거름) |
| interview_questions | 인재상마다 질문 1개 | `criterion_id`: 어느 인재상을 보는 질문인지 |
| interview_answers | 답변 + 피드백 | `attempt_no`: 1차, 2차 답변 / `feedback`: JSON 컬럼 |

## 코드에서 볼 부분
- **`Mapped[int] = mapped_column(...)`**: V5 models.py와 같은 SQLAlchemy 2.0 방식입니다. `Mapped[str | None]`처럼 `None`이 있으면 NULL 허용 컬럼이 됩니다.
- **`ForeignKey("companies.id")`**: 다른 테이블의 id를 가리키는 외래 키입니다.
- **`relationship(...)`**: 파이썬에서 `company.criteria`처럼 연결된 행을 꺼내 쓸 수 있게 해 줍니다. DB 컬럼이 따로 생기지는 않습니다.
- **`feedback: Mapped[dict] = mapped_column(JSON)`**: 피드백 결과(항목별 판정, 근거 문장, 고칠 점, 고쳐 쓴 답변)를 표 하나로 따로 만들지 않고 JSON 한 칸에 넣습니다. 작업량을 줄이려는 선택이고, 나중에 "준비도" 기능을 만들 때 별도 테이블로 옮깁니다.
- **`init_db.py`의 `seed_companies()`**: 같은 이름의 회사가 이미 있으면 건너뜁니다. 그래서 여러 번 실행해도 데이터가 두 번 들어가지 않습니다.
- **`company.criteria.append(...)`** 후 `session.add(company)`만 하면 인재상 행도 같이 저장됩니다. relationship 덕분입니다.

참고: 설치하신 MariaDB 11.4에는 VECTOR 타입이 없습니다(11.7부터). 이번 MVP는 벡터 검색을 쓰지 않으니 문제없고, 나중에 이력서 기반 질문(RAG)을 만들 때 11.8로 올리면 됩니다.

## 직접 해 볼 것
```powershell
cd C:\Users\svc06\OneDrive\Desktop\interview_coach
.\.venv\Scripts\Activate.ps1
python -m backend.init_db
```
기대 결과:
```text
[1/2] 면접 코치 테이블 생성 (기존 테이블은 그대로 둡니다)
[2/2] 회사/인재상 데이터 입력
초기화 성공: 새 회사 5곳 추가
```
한 번 더 실행하면 `새 회사 0곳 추가`가 나와야 합니다. (중복 입력 없음 확인)

## 확인 (끝났다는 기준)
```powershell
python -c "from sqlalchemy import inspect; from backend.db import engine; print(sorted(inspect(engine).get_table_names()))"
python -c "from sqlalchemy import select, func; from backend.db import SessionLocal; from backend.models import Company, TalentCriterion as T; s=SessionLocal(); print(s.scalar(select(func.count(Company.id))), '곳 /', s.scalar(select(func.count(T.id))), '개 인재상')"
```
- 첫 줄: 테이블 6개 (`coach_learners`, `companies`, `interview_answers`, `interview_questions`, `interview_sessions`, `talent_criteria`)
- 둘째 줄: `5 곳 / 20 개 인재상`

HeidiSQL이나 DBeaver 같은 DB 도구가 있으면 `talent_criteria` 테이블을 열어 회사별 항목과 출처가 들어갔는지 눈으로 봐도 좋습니다.

결과를 알려 주시면 3단계(접근 코드: 로그인 없이 내 기록만 보기)를 드릴게요.
