# STEP 16. 🔄 질문 다시 받기 (같은 인재상 항목, 겹치지 않는 새 질문)

## 동작 규칙
| 지금 질문에 답변이 | 버튼을 누르면 | 이유 |
|---|---|---|
| **없음** | 질문 글만 새 질문으로 **바뀜** | 잃을 기록이 없음 |
| **있음** | 예전 질문 + 답변/피드백은 **그대로 남기고**, 같은 번호(Q1 등)에 새 질문을 **추가** | 피드백은 "그 질문"에 대한 평가라서, 질문 글만 바꾸면 기록이 엉뚱해짐 |

- 화면에는 항상 **가장 최근 질문**이 보여요. 예전 질문은 아래 **🕘 이전 질문 기록**에서 볼 수 있어요.
- 새 질문을 만들 때 **이 면접에서 같은 항목으로 했던 질문을 모두** LLM에게 보여 주고 "같은 장면, 같은 압박 방법, 같은 문장 구조 금지"라고 해요.
- 그래도 똑같은 질문이 나오면 서버가 막고 "한 번 더 눌러 주세요"라고 알려 줘요.
- 압박면접 프롬프트(STEP 11)와 RAG 참고글(STEP 15)은 그대로 적용돼요.

**DB 테이블은 바꾸지 않아요.** 같은 `order_no`를 가진 질문 행이 여러 개 생길 수 있게 쓰는 방식이에요.

---

## 받을 파일 (모두 교체, 테스트는 선택)
| 파일 | 바뀐 것 |
|---|---|
| `backend\interview_repo.py` | `get_regenerate_context()`, `replace_or_add_question()` 추가 |
| `backend\interview_service.py` | `generate_questions(avoid=...)`, `regenerate_question()` 추가 |
| `backend\interview_api.py` | `POST /api/interview/questions/{id}/regenerate` 추가 (API 9개) |
| `interview_streamlit_app.py` | 🔄 버튼, 질문을 번호별로 묶기, 🕘 이전 질문 기록 |
| `tests\test_regenerate.py` | 🆕 선택. 테스트 3개 (전체 30 passed) |

---

## 핵심 코드 설명

### 1) 답변 유무로 "바꾸기"와 "추가하기" 나누기 (`interview_repo.py`)
```python
has_answers = session.scalar(
    select(func.count(InterviewAnswer.id)).where(InterviewAnswer.question_id == question.id)
) > 0
if not has_answers:
    question.question_text = new_text              # UPDATE: ORM 객체 값만 바꾸면 commit 때 반영
else:
    session.add(InterviewQuestion(                   # INSERT: 같은 세션, 같은 항목, 같은 번호
        session_id=question.session_id, criterion_id=question.criterion_id,
        order_no=question.order_no, question_text=new_text,
    ))
```
ORM에서는 `UPDATE` 문을 직접 쓰지 않아요. 불러온 객체의 속성을 바꾸면 `session_scope()`가 끝날 때 commit 하면서 UPDATE가 나가요.

### 2) 겹치지 않게 (`interview_service.py`)
```python
if avoid:
    user_input += "<이미 한 질문>\n- ...\n</이미 한 질문>\n위 질문들과 겹치지 않는 새 질문을 만드세요. ..."
```
새 함수를 따로 만들지 않고, 원래 `generate_questions()`에 `avoid` 인자 하나만 더했어요. 항목 1개짜리 회사 dict를 넘기면 질문 1개가 나와요.

### 3) 화면: 번호별로 묶어서 최신만 보여 주기 (`interview_streamlit_app.py`)
```python
groups = {}
for item in sorted(interview["questions"], key=lambda x: (x["order_no"], x["question_id"])):
    groups.setdefault(item["order_no"], []).append(item)
q = groups[order_no][-1]        # question_id가 가장 큰 것 = 가장 최근 질문
older = groups[order_no][:-1]   # 🕘 이전 질문 기록
```

---

## 확인하기
1. 아무 회사로 새 면접을 시작하세요.
2. **답변 없이** 🔄를 누르세요. 질문이 바뀌고, 🕘 기록은 생기지 않아야 해요.
3. 답변을 하나 내고 🔄를 누르세요. 새 질문이 나오고, 아래 **🕘 이전 질문 기록 1개**에 예전 질문과 답변이 남아 있어야 해요.
4. 🔄를 2~3번 더 눌러 보세요. 같은 장면(예: 계속 "실패" 얘기)만 반복되지 않는지 보세요.
5. uvicorn 창에 `[RAG] 질문용 참고 자료 n개`는 🔄 때는 찍히지 않아요(로그는 면접 시작 때만). 동작은 같아요.
