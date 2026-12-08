# STEP 12. 맞춤법 검사 + 말하기(스피칭) 피드백

## 먼저: 무엇이 되고 무엇이 안 되나 (솔직하게)

| 기능 | 가능? | 방법 |
|---|---|---|
| 맞춤법, 띄어쓰기, 오타 찾기 | ✅ | LLM이 틀린 곳 목록을 만들고, **고친 글은 서버가 직접** 만듭니다 |
| [모두 적용]으로 답변칸 고치기 | ✅ | 버튼 하나로 답변칸이 고친 글로 바뀝니다 |
| 군말 횟수 (음, 어, 그, 약간, 뭔가, 그러니까) | ✅ (일부) | 서버가 정규식으로 셉니다. 단, 받아쓰기 AI가 군말을 **지워 버릴 때가 있어서** 실제보다 적게 나올 수 있어요 |
| 말 속도 (1분당 글자 수) | ✅ (대략) | [말하기 시작]~[정지] 시간으로 계산합니다. 생각하느라 멈춘 시간도 들어가요 |
| 구어체, 반말, 반복, 문장 안 끝맺기 | ✅ | LLM이 받아쓴 글을 보고 판단합니다 |
| 목소리 크기, 떨림, 억양, 발음, 자신감 | ❌ | 우리는 소리가 아니라 **받아쓴 글자만** 받습니다. 이건 소리 파일을 따로 분석해야 해서 이번엔 뺐어요 |

---

## 받을 파일 (7개)
`step12/files/` 안의 파일을 `interview_coach` 폴더의 같은 위치에 넣으세요.

| 파일 | 새 파일? | 바뀐 것 |
|---|---|---|
| `backend\answer_check.py` | 🆕 새 파일 | 맞춤법 검사 + 말하기 피드백 |
| `backend\schemas.py` | 교체 | 답변 요청에 `spoken_text`, `speech_seconds` 추가. `SpellCheckRequest` 추가 |
| `backend\interview_api.py` | 교체 | `/spellcheck` API 추가. 마이크 답변이면 말하기 피드백을 붙임 |
| `backend\realtime_api.py` | 교체 | 받아쓰기 프롬프트 1줄: "군말도 지우지 말고 적어라" |
| `realtime_mic.py` | 교체 | 받아쓴 글과 함께 **말한 시간(초)**도 넘겨줌 |
| `interview_streamlit_app.py` | 교체 | 맞춤법 검사 버튼, 말하기 피드백 화면 |
| `tests\test_answer_check.py` | 🆕 (선택) | 테스트 8개. `tests` 폴더가 있을 때만 |

`interview_service.py`(STEP 11 압박면접)는 **건드리지 않았어요.** `.md` 파일은 받지 않아도 됩니다.

---

## 핵심 코드 설명 (공부용)

### 1) 맞춤법: LLM에게 "글 전체"를 다시 쓰게 하지 않는 이유 (`answer_check.py`)
LLM에게 "고쳐 줘"라고 하면 맞춤법만이 아니라 **내용이나 말투까지 슬쩍 바꿉니다.** 그래서 LLM은 `{wrong, right, reason}` 목록만 주고, 서버가 직접 바꿉니다.

```python
def apply_corrections(text: str, raw: dict) -> dict:
    corrected = text
    kept = []
    for item in raw.get("corrections", []):
        wrong = str(item.get("wrong", ""))
        right = str(item.get("right", ""))
        if not wrong.strip() or wrong == right or wrong not in corrected:
            continue                                   # 원문에 없는 교정 = 지어낸 것 → 버림
        if abs(len(wrong) - len(right)) > max(3, len(wrong) // 2):
            continue                                   # 길이가 크게 바뀜 = 문장을 바꾼 것 → 버림
        corrected = corrected.replace(wrong, right, 1)
        kept.append({"wrong": wrong, "right": right, "reason": ...})
    return {"corrections": kept, "corrected_text": corrected}
```
STEP 6에서 "인용문이 답변에 없으면 버린다"와 같은 생각입니다. **LLM 출력은 서버에서 한 번 더 검사합니다.**

### 2) 말하기: 숫자는 서버가 센다
LLM은 "음이 몇 번 나왔나" 같은 숫자 세기를 자주 틀립니다. 그래서 군말 횟수와 말 속도는 파이썬이 셉니다.

```python
FILLER_PATTERN = re.compile(
    r"(?<![가-힣A-Za-z0-9])(음+|어+|아+|에+|그+|저기|뭐랄까|약간|뭔가|그러니까)(?=[\s,.?!…]|$)"
)
```
- `(?<![가-힣...])`: 앞에 글자가 붙어 있지 않을 때만 (뒤를 돌아보는 조건)
- `(?=[\s,.?!…]|$)`: 뒤에 띄어쓰기나 문장부호가 올 때만 (앞을 내다보는 조건)
- 그래서 단독으로 쓴 "그"는 세지만 "**그**때", "**그**래서"는 세지 않습니다.

말 속도 = 띄어쓰기를 뺀 글자 수 ÷ 말한 분. 200 미만은 느린 편, 380 초과는 빠른 편으로 봤어요(참고용 기준).

### 3) 말하기 피드백은 "처음 받아쓴 글"로 한다
마이크로 말한 뒤 답변칸을 고쳐서 내면, 고친 글로는 말버릇을 알 수 없어요. 그래서 화면이 **고치기 전 원문(`spoken_text`)**을 따로 기억해 두었다가 같이 보냅니다.

```python
class AnswerRequest(BaseModel):
    answer_text: str = Field(min_length=10, max_length=MAX_ANSWER_CHARS)
    spoken_text: str | None = Field(default=None, max_length=MAX_ANSWER_CHARS * 2)
    speech_seconds: float | None = Field(default=None, gt=0, le=300)
```
`None`이 기본값이라 예전처럼 `answer_text`만 보내도 그대로 동작합니다. (하위 호환)

말하기 결과는 `feedback["speech"]`에 넣어요. feedback이 JSON 컬럼이라 **DB 테이블은 바꾸지 않습니다.**

### 4) 화면: `st.form`을 뺀 이유
폼 안의 입력칸은 [제출]을 눌러야 값이 서버로 갑니다. 그러면 [맞춤법 검사] 버튼이 지금 쓰고 있는 글을 읽을 수 없어요. 그래서 폼을 빼고 버튼 두 개를 나란히 뒀습니다.

[모두 적용]은 `on_click` 콜백으로 답변칸 값을 바꿉니다. Streamlit은 입력칸이 화면에 그려진 **뒤에는** 그 값을 코드로 못 바꾸는데, 콜백은 다시 그리기 **전에** 실행되기 때문에 가능해요.

---

## 실행해서 확인하기
uvicorn은 `--reload`라 파일 저장 시 자동 반영됩니다. Streamlit은 새로고침하세요.

**① 맞춤법**: 답변칸에 `프로젝트가 늦어져서 걱정이 됬지만 몇일 동안 열심히 할께요 라고 말했습니다.`를 쓰고 [✏️ 맞춤법 검사]를 누르세요.
- 됬지만→됐지만, 몇일→며칠, 할께요→할게요가 나오는지
- [모두 적용]을 누르면 답변칸이 바뀌는지
- 검사 뒤 답변을 고치면 "다시 검사해 주세요"가 뜨는지

**② 말하기**: [🎤 말하기 시작]을 누르고 일부러 "음… 어… 저는 그 동아리에서 완전 열심히 해 가지고…"처럼 말한 뒤 [정지] → 제출하세요.
- 답변칸 아래에 "🎤 마이크 답변입니다"가 뜨는지
- 피드백에 **🎤 말하기 피드백**(말 속도, 군말 횟수, 말버릇)이 나오는지
- 군말이 0으로 나오면, 받아쓰기 AI가 군말을 지운 거예요. 이건 한계라서 알려 주시면 됩니다.

**③ 텍스트로만 쓴 답변**에는 말하기 피드백이 **안** 나와야 정상입니다.

**④ (선택) 테스트**: `pytest -q` → `20 passed`. 단, `tests` 폴더가 있어야 합니다.
