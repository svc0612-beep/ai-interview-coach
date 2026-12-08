# STEP 19. 📊 회사별 준비도

## 무엇을 보여 주나요?
사이드바에 **📊 회사별 준비도** 버튼이 생겨요. 누르면 내가 연습한 회사마다 이렇게 보여요.

```
SK하이닉스  2 / 6                     답변 5개 · 마지막 연습 2026-12-06
████████░░░░░░░░░░░░░░
🟢 Bar Raising — 충분 · 2026-12-06
🟡 AI Driven — 보완 필요 · 2026-12-06
⚪ One Team — 안 보임 · 2026-12-05
➖ Innovation — 아직 안 해 봄
...
👉 다음 연습 추천: Innovation
[이 회사로 새 면접 시작]
```
- 그래프나 점수 대신 **"남은 항목이 무엇인지"**를 바로 보여 줘요. (설계 계획서 8번 기능)
- **LLM을 쓰지 않아요.** 이미 저장된 피드백을 DB에서 모아 세기만 해요. 비용도 0원이에요.
- **DB 변경도 없어요.** `init_db`나 SQL을 실행할 필요가 없어요.

## 어떻게 세나요? (규칙)
| 규칙 | 이유 |
|---|---|
| 그 항목을 **목표로 한 질문**(꼬리질문 포함)의 답변만 셈 | 다른 항목을 노린 질문에서 덤으로 받은 판정은 그 항목을 제대로 물어본 게 아니라서 |
| 여러 번 답했으면 **가장 최근 판정** | 예전에 충분이었어도 최근에 약하게 답했다면 지금 실력은 최근 것 |
| 다음 연습 추천 순서: 안 해 봄 → 안 보임 → 보완 필요 | 아예 비어 있는 항목부터 채우는 게 효과가 커서 |

---

## 받을 파일
| 파일 | 바뀐 것 |
|---|---|
| `backend\interview_repo.py` | 맨 아래에 `get_readiness()`, `_next_to_practice()` 추가 |
| `backend\interview_api.py` | `GET /api/interview/readiness` 추가 (API 11개) |
| `interview_streamlit_app.py` | 📊 버튼, `readiness_screen()`, 준비도에서 고른 회사로 바로 면접 시작 |
| `tests\test_readiness.py` | 🆕 선택. 테스트 2개 → 전체 **37 passed** |

---

## 핵심 코드 설명 (ORM 집계 공부용)

### 1) JOIN 3번 + GROUP BY (`get_readiness` ①)
```python
select(
    Company.id, Company.name,
    func.count(InterviewAnswer.id).label("answer_count"),     # COUNT(...)
    func.max(InterviewAnswer.created_at).label("last_at"),    # MAX(...)
)
.join(InterviewSession, InterviewSession.company_id == Company.id)
.join(InterviewQuestion, InterviewQuestion.session_id == InterviewSession.id)
.join(InterviewAnswer, InterviewAnswer.question_id == InterviewQuestion.id)
.where(InterviewSession.learner_id == learner_id)              # 내 기록만
.group_by(Company.id, Company.name)
.order_by(func.max(InterviewAnswer.created_at).desc())         # 최근에 연습한 회사부터
```
실제로 나가는 SQL은 거의 이렇게 생겼어요.
```sql
SELECT companies.id, companies.name, COUNT(interview_answers.id), MAX(interview_answers.created_at)
FROM companies
JOIN interview_sessions  ON interview_sessions.company_id = companies.id
JOIN interview_questions ON interview_questions.session_id = interview_sessions.id
JOIN interview_answers   ON interview_answers.question_id = interview_questions.id
WHERE interview_sessions.learner_id = ?
GROUP BY companies.id, companies.name
ORDER BY MAX(interview_answers.created_at) DESC
```
- `.label("answer_count")`를 붙이면 결과에서 `row.answer_count`처럼 이름으로 꺼낼 수 있어요. (SQL의 `AS`)
- `select(Company)`가 아니라 `select(Company.id, ...)`처럼 **컬럼을 골라** 가져오면 ORM 객체가 아니라 **Row**(튜플 비슷한 것)가 와요.
- 답변이 하나도 없는 회사는 JOIN에서 빠지니, "연습한 회사만" 자연스럽게 나와요.

### 2) `IN (...)`으로 한 번에 가져오기 (②)
```python
select(TalentCriterion).where(TalentCriterion.company_id.in_(company_ids))
```
회사마다 따로 조회하면 회사 수만큼 쿼리가 나가요(N+1 문제). `in_()`으로 한 번에 가져와요.

### 3) 판정은 왜 SQL이 아니라 파이썬에서? (③)
판정(`strong` 등)은 `feedback` **JSON 컬럼 안**에 있어요. MariaDB에는 `JSON_TABLE`이 있지만 테스트용 SQLite와 문법이 달라요. 그래서 DB에서는 **필요한 행만 오래된 순으로** 가져오고, 파이썬에서 덮어쓰며 "가장 최근 판정"을 남겨요.
```python
for criterion_id, feedback, created_at in answer_rows:      # 오래된 → 최근 순서
    for item in feedback.get("criteria", []):
        if item.get("criterion_id") == criterion_id:          # 목표 항목 판정만
            latest[criterion_id] = {...}                       # 나중 것이 앞의 것을 덮어씀
```
설계 계획서에는 판정을 `answer_feedbacks` 테이블에 따로 두는 안이 있었어요. 범위를 줄이면서 JSON 하나로 합쳤고, 그 대가로 이 부분은 파이썬에서 해요. 판정을 SQL로 바로 세고 싶어지면 그때 테이블을 나누면 돼요.

### 4) 화면 이동: `view` 상태 하나 추가
```python
if st.session_state.view == "readiness":
    readiness_screen()
elif st.session_state.session_id is None:
    company_screen()
else:
    interview_screen(...)
```
[이 회사로 새 면접 시작]은 `pick_company`에 회사 id를 적어 두고, 회사 고르는 화면의 selectbox가 그 회사를 처음부터 선택해요.

---

## 확인하기
uvicorn은 `--reload`라 자동 반영, Streamlit은 새로고침.
1. 사이드바 **📊 회사별 준비도**를 누르세요. 지금까지 답한 회사들이 나와요.
2. 숫자가 맞는지 보세요. 예: 어떤 항목의 피드백에서 🎯 목표 항목이 🟢였다면 그 항목은 🟢.
3. 🟢였던 항목에 일부러 짧게 다시 답해 보세요. 🟡/⚪로 바뀌면 "가장 최근 판정" 규칙이 동작하는 거예요.
4. **[이 회사로 새 면접 시작]**을 누르면 회사 선택 화면에 그 회사가 골라져 있어야 해요.
5. (선택) `pytest -q` → `37 passed`
6. (선택) 브라우저에서 `http://127.0.0.1:9100/docs` → `GET /api/interview/readiness`로 JSON도 보세요. (X-Access-Code 헤더 필요)

## 다음 후보: 오늘의 3문제
준비도에서 **약한 항목 2개 + 오래 연습 안 한 항목 1개**를 골라 오늘 풀 질문 3개를 만들어 주는 기능이에요. 계획서에서는 LLM이 "약한 항목 조회" 도구를 호출하는 방식(tool calling)으로 잡아 뒀어요.

## 수정 (16:05): `localhost:8502`만 쳐도 같은 사용자로 들어가기 (쿠키)
**문제:** `streamlit run`이 자동으로 여는 탭은 주소에 `?code=`가 없어서, 열 때마다 새 사용자가 생겼어요.
**고친 것:** 접근 코드를 브라우저 **쿠키**(`coach_code`, 1년)에 기억해 둬요. 찾는 순서는 이래요.
1. 주소의 `?code=`
2. 쿠키
3. 둘 다 없을 때만 새 코드 만들기
```python
saved = st.context.cookies.get(COOKIE_NAME)       # 읽기: 파이썬에서 바로 (읽기 전용)
st.html("<script>document.cookie = 'coach_code=...; path=/; max-age=31536000; SameSite=Lax';</script>",
        unsafe_allow_javascript=True)              # 쓰기: 파이썬은 쿠키를 못 써서 브라우저 JS로
```
- 다시 받을 파일: `interview_streamlit_app.py`
- 이제 `--server.headless true`를 빼고 예전처럼 실행해도 돼요.
- 한계: 쿠키는 **그 브라우저에만** 있어요. 폰이나 다른 브라우저는 여전히 QR이나 `?code=` 주소로 들어가야 해요. 브라우저 쿠키를 지우면 다시 새 사용자가 생겨요.
