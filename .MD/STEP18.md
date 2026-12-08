# STEP 18. 꼬리질문 이어가기

## 무엇이 바뀌나요?
지금까지 꼬리질문은 피드백 아래에 **글로만** 나왔어요. 이제는 꼬리질문마다 **[↳ 이 꼬리질문에 답하기]** 버튼이 생겨요.

```
본 질문 ──답변──▶ 피드백 (꼬리질문 2~3개)
                    │  [↳ 이 꼬리질문에 답하기]
                    ▼
            꼬리질문 1 ──답변──▶ 피드백 (새 꼬리질문)
                                  │
                                  ▼
                          꼬리질문 2 ── … (3단계까지)
```

- 꼬리질문에 답하면, 면접관(LLM)이 **바로 앞 질문과 앞 답변을 같이 보고** 평가해요.
  - 앞 답변보다 **새로 나온 사실**(숫자, 이유, 비교, 확인 방법)이 있는지 봐요.
  - 앞 답변과 **말이 다른 곳**이 있는지 봐요.
  - 같은 말만 반복하면 첫인상에서 그렇다고 말해요.
- 질문 아래 **"답할 질문"**에서 `본 질문 / ↳ 꼬리1 / ↳↳ 꼬리2`를 골라 오갈 수 있어요.
- 꼬리질문은 **3단계까지**예요. 실제 면접에서도 3번 넘게 파고드는 일은 드물어요.
- 버튼을 두 번 눌러도 같은 꼬리질문이 두 개 생기지 않아요. 이미 만든 질문은 **[이미 만든 꼬리질문 보기]**로 바뀌어요.
- 🔄 다른 질문 받기는 **본 질문**을 골랐을 때만 나와요.

---

## 이번엔 DB 테이블을 고쳐야 해요 (ALTER TABLE)
"이 꼬리질문은 **어느 질문에서 나왔는지**"를 저장할 칸이 필요해요. 꼬리질문도 같은 `interview_questions` 테이블에 넣고, 부모 질문 id를 적어 둬요.

| id | question_text | parent_question_id |
|---|---|---|
| 10 | 본 질문 | NULL |
| 25 | 꼬리질문 1 | 10 |
| 26 | 꼬리질문 2 | 25 |

이렇게 **자기 테이블을 가리키는 FK**를 "자기 참조(self-referencing)"라고 해요. 댓글의 대댓글, 조직도의 상사-부하도 같은 방식이에요.

**왜 `init_db`로 안 되나요?** `create_all()`은 **없는 테이블만** 만들어요. 이미 있는 테이블에 컬럼을 추가해 주지 않아요. 그래서 이번엔 SQL을 직접 실행해요. (실제 회사에서는 이런 변경을 Alembic 같은 마이그레이션 도구로 관리해요.)

---

## 받을 파일
| 파일 | 바뀐 것 |
|---|---|
| `02_add_parent_question.sql` | 🆕 **interview_coach 폴더 바로 아래**에 두세요 (실행용) |
| `backend\models.py` | `InterviewQuestion.parent_question_id` 추가 |
| `backend\interview_repo.py` | `create_follow_up()` 추가, 피드백 context에 앞 질문과 앞 답변, 꼬리질문은 🔄 금지 |
| `backend\interview_service.py` | 피드백 프롬프트에 `<이전 질문과 답변>` 넣기 |
| `backend\schemas.py` | `FollowUpRequest` 추가 |
| `backend\interview_api.py` | `POST /api/interview/questions/{id}/follow-ups` 추가 (API 10개) |
| `interview_streamlit_app.py` | 꼬리질문 버튼, "답할 질문" 선택, 답변 입력을 `answer_area()` 함수로 분리 |
| `tests\test_follow_up.py` | 🆕 선택. 테스트 3개 → 전체 **35 passed** |

---

## 핵심 코드 설명

### 1) 자기 참조 FK (`models.py`)
```python
parent_question_id: Mapped[int | None] = mapped_column(
    ForeignKey("interview_questions.id", name="fk_question_parent"), nullable=True, default=None
)
```
`int | None` + `nullable=True`: 본 질문은 부모가 없으니 NULL이에요.

### 2) 아무 글이나 질문으로 못 넣게 (`interview_repo.py`)
```python
allowed = [str(q).strip() for q in (last_feedback or {}).get("follow_up_questions", [])]
if text not in allowed:
    raise NotFound("이 질문의 마지막 피드백에 없는 꼬리질문입니다.")
```
API는 화면에서 보낸 글을 그대로 믿지 않아요. **서버가 저장해 둔 피드백에 실제로 있는 꼬리질문**만 받아요. STEP 6의 "인용문이 답변에 없으면 버린다"와 같은 생각이에요.

### 3) 깊이 세기
```python
def _depth(session, question):
    depth = 0
    while question.parent_question_id:      # 부모를 따라 올라가며 셈
        question = session.get(InterviewQuestion, question.parent_question_id)
        depth += 1
    return depth
```

### 4) 같은 버튼을 두 번 눌러도 1개만 (멱등성)
이미 같은 부모, 같은 글의 꼬리질문이 있으면 새로 만들지 않고 그 id를 돌려줘요.

### 5) 피드백에 앞 답변 넣기 (`interview_service.py`)
```python
if parent:
    parent_text = f"<이전 질문과 답변>\n질문: ...\n답변: ...\n</이전 질문과 답변>\n이번 질문은 위 답변에 대한 면접관의 꼬리질문입니다.\n\n"
```
프롬프트에는 "새 사실이 나왔는지, 앞뒤가 맞는지 first_impression에서 짚으라"는 규칙을 한 줄 더했어요.

### 6) 화면: 버튼을 누른 뒤 선택 바꾸기 (`interview_streamlit_app.py`)
```python
st.session_state[follow["goto_key"]] = result["question_id"]   # 버튼 안에서는 "가고 싶은 곳"만 적고
st.rerun()
...
if st.session_state.get(goto_key) in by_id:                     # 다음 실행 때 라디오를 그리기 "전"에 옮김
    st.session_state[target_key] = st.session_state.pop(goto_key)
```
Streamlit은 **이미 화면에 그린 위젯의 값을 같은 실행 안에서 바꿀 수 없어요.** 그래서 "갈 곳"을 따로 적어 두고, 다시 실행될 때 라디오보다 먼저 옮겨 담아요. STEP 12에서 답변칸 비우기(`clear_...`)와 같은 방법이에요.

"답할 질문" 라벨에는 ✅/⬜를 일부러 안 넣었어요. 답변 뒤 라벨 글자가 바뀌면 Streamlit 라디오가 선택 표시를 잃어버리는 걸 테스트하다 발견했어요.

---

## 실행 순서

**① uvicorn과 Streamlit을 끄세요** (Ctrl+C). 테이블을 바꾸는 동안 서버가 쓰지 않게요.

**② (권장) 백업** — STEP 13과 같은 명령이에요.
```powershell
cd C:\Users\svc06\OneDrive\Desktop\interview_coach
& "C:\Program Files\MariaDB 11.8\bin\mariadb-dump.exe" -u root -p -P 3307 --databases llm_ai_lab --result-file="C:\Users\svc06\OneDrive\Desktop\interview_coach\backup_before_step18.sql"
```

**③ 컬럼 추가**
```powershell
Get-Content .\02_add_parent_question.sql | & "C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p -P 3307
```
마지막에 컬럼 목록이 나오고, 그 안에 `parent_question_id  int(11)  YES  MUL  NULL`이 보이면 성공이에요.
- `Duplicate column name 'parent_question_id'`가 나오면 이미 추가된 거예요. 그대로 다음으로 가세요.

**④ 파일 교체 후 서버 다시 켜기** (uvicorn, Streamlit)

**⑤ 확인하기**
1. 예전 면접을 열어 보세요. 그대로 잘 보여야 해요. (예전 질문은 전부 "본 질문")
2. 새 면접에서 답변을 내면, 피드백의 꼬리질문 옆에 **[↳ 이 꼬리질문에 답하기]**가 보여요.
3. 누르면 질문 아래 **"답할 질문"**이 `↳ 꼬리1`로 바뀌고, "바로 앞 답변"이 보여요.
4. 꼬리질문에 일부러 **앞 답변과 같은 말만** 해 보세요. 첫인상에서 "새 내용이 없다"고 짚는지 보세요.
5. 이번엔 **숫자나 확인 방법을 더해서** 답해 보세요. 평가가 달라지는지 보세요.
6. (선택) `pytest -q` → `35 passed`

## 오류가 나면
| 증상 | 원인 |
|---|---|
| `Unknown column 'interview_questions.parent_question_id'` | ③을 안 했음. 면접 화면이 아예 안 열려요 |
| `Can't create table ... (errno: 150 "Foreign key constraint is incorrectly formed")` | `id` 타입이 달라서. 그 오류를 보내 주세요 |
| 꼬리질문 버튼을 누르면 "피드백에 없는 꼬리질문" | STEP 18 전에 받은 피드백이면 정상 동작해야 해요. 이 오류가 나면 화면을 보내 주세요 |
