# STEP 15. RAG 3단계: 검색한 회사 자료를 질문과 피드백에 넣기

STEP 14에서 검색이 잘 되는 걸 확인했어요. (현대자동차 "실패하고 다시 도전" → 1등 `도전`, 거리 0.50)
이제 그 검색 결과를 실제 면접에 연결해요.

## 어디에 쓰나요?
| 언제 | 무엇으로 검색 | 무엇을 찾나 | 어디에 쓰나 |
|---|---|---|---|
| 면접 시작 (질문 만들기) | 회사 이름 + 인재상 항목 이름 | **참고글만** (`kind="reference"`: Hyundai Way, 배민 미션 등) | 질문 프롬프트. 인재상 항목은 이미 다 들어가니 그 밖의 원문만 더함 |
| 답변 제출 (피드백) | 질문 + **내 답변** | 모든 조각 중 내 답변과 뜻이 가까운 3개 | 피드백 프롬프트 + 새 항목 **🏢 이 회사 기준으로 보면** |

그리고 피드백 아래에 **🔎 피드백에 참고한 회사 자료**를 펼쳐 볼 수 있어요. 어떤 근거로 피드백했는지 사용자가 직접 확인할 수 있게 하려는 거예요.

참고글이 있는 회사는 현대자동차, 우아한형제들, 카카오, 메가존클라우드, LG에너지솔루션 5곳이에요. 나머지 회사는 질문 만들기에서는 RAG 효과가 거의 없고, 피드백에서만 쓰여요.

---

## 받을 파일 (모두 교체)
| 파일 | 바뀐 것 |
|---|---|
| `backend\config.py` | `RAG_ENABLED` 스위치 추가 |
| `backend\rag_search.py` | `kind` 필터, 거리 0.8 넘는 조각 버리기, `safe_search()` 추가 |
| `backend\interview_repo.py` | 피드백 context에 `company_id` 추가 (1줄) |
| `backend\interview_service.py` | 프롬프트에 `[자료1]...` 넣기, `company_fit` 항목 추가 |
| `backend\interview_api.py` | 질문 만들기와 피드백 전에 검색 |
| `interview_streamlit_app.py` | 🏢 회사 기준 평가, 🔎 참고 자료 보기 |
| `tests\conftest.py`, `tests\test_rag.py` | (선택) 테스트 3개 추가 |

STEP 11(압박면접)과 STEP 12(맞춤법, 말하기) 내용이 그대로 들어 있는 최신본이에요. DB 테이블은 바뀌지 않아요(`init_db` 다시 안 해도 됨).

---

## 핵심 코드 설명 (공부용)

### 1) RAG가 실패해도 면접은 멈추지 않게 (`rag_search.py`)
```python
def safe_search(company_id, query, k=3, kind=None) -> list[dict]:
    if not config.RAG_ENABLED:
        return []
    try:
        return search_chunks(company_id, query, k=k, kind=kind, max_distance=MAX_DISTANCE)
    except (SQLAlchemyError, OpenAIError, RuntimeError) as exc:
        logger.warning("RAG 검색 실패, RAG 없이 진행합니다: %s", exc)
        return []
```
RAG는 "있으면 더 좋은" 근거예요. 임베딩 API가 잠깐 안 되더라도 사용자는 면접을 계속해야 하니까, 실패하면 빈 목록을 주고 예전 방식으로 진행해요.

`max_distance=0.8`: 거리가 너무 먼 조각은 "관련 없음"으로 보고 버려요. 관계없는 자료를 넣으면 LLM이 억지로 연결해서 오히려 피드백이 이상해져요.

### 2) 자료에 번호 붙여 넣기 (`interview_service.py`)
```python
def _references_text(references):
    lines = [f"[자료{i}] {r['content']}" for i, r in enumerate(references, start=1)]
    return "\n\n<회사 참고 자료 (인재상 원문에서 검색한 조각)>\n" + "\n".join(lines) + "\n</회사 참고 자료>"
```
번호를 붙여 두면 LLM이 `company_fit`에 `[자료2]`처럼 근거를 표시할 수 있고, 화면에서 그 번호의 원문을 펼쳐 확인할 수 있어요.

### 3) 근거 목록은 LLM이 아니라 서버가 저장
```python
feedback["rag_sources"] = [{"no": i, "content": ..., "source": ..., "distance": ...} for ...]
if not feedback["rag_sources"]:
    feedback["company_fit"] = ""     # 자료가 없으면 회사 연결 평가도 비움
```
"어떤 자료를 줬는지"는 서버가 확실히 아는 사실이라 서버가 넣어요. 자료가 하나도 없는데 LLM이 회사 얘기를 쓰면 지어낸 것이니 지워요. STEP 6의 "인용문이 답변에 없으면 버린다"와 같은 생각이에요.

### 4) 테스트에서 실제 OpenAI를 부르지 않게 (`conftest.py`)
```python
os.environ["RAG_ENABLED"] = "0"
```
`.env`에 진짜 API 키가 있는 PC에서 `pytest`를 돌려도 임베딩 비용이 나가지 않아요. RAG 테스트는 가짜 임베딩으로 따로 해요.

---

## 실행해서 확인하기
uvicorn은 `--reload`라 자동 반영되고, Streamlit은 새로고침하면 돼요.

**① 현대자동차로 새 면접 시작**
- 질문에 "작은 실행", "회복탄력성", "데이터 기반" 같은 **Hyundai Way 표현**이 섞여 나오는지 보세요. (참고글이 질문에 쓰인 것)

**② 답변 제출**
- **🏢 이 회사 기준으로 보면**에 `[자료n]`이 붙은 1~2문장이 나오는지
- 맨 아래 **🔎 피드백에 참고한 회사 자료**를 펼치면, 그 번호의 원문과 거리가 보이는지

**③ 비교해 보기 (선택)**: `.env`에 `RAG_ENABLED=0`을 넣고 uvicorn을 다시 켠 뒤 같은 회사로 해 보세요. 🏢와 🔎가 사라지고 예전처럼 동작해요. 확인한 뒤에는 그 줄을 지우세요.

**④ (선택) 테스트**: `pytest -q` → `26 passed`

결과(질문 예시 1개 + 🏢 문장)를 보내 주세요.
