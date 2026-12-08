# STEP 17. "정답보다 과정": 사고력·문제 해결 과정 평가

## 왜 이걸 넣나요? (요즘 트렌드)
AI로 자소서나 모범 답안을 누구나 만들 수 있게 되면서, 면접은 "무엇을 했나"보다 **"어떻게 생각했고, 무엇과 비교해 골랐고, 어떻게 확인했나"**를 보는 쪽으로 가고 있어요. AI를 쓰는지보다 **AI 결과를 검증하고 판단하는 능력**을 보는 곳도 늘고 있어요.

참고한 기사 (제목 기준으로 확인한 흐름):
- [SK하이닉스 "자소서 말고 AI 켜세요"...대기업 채용이 달라졌다](https://v.daum.net/v/7EqzU9rNwv)
- [[채용트렌드 2026] AI리터러시, 이제 모든 직무에서 요구되는 필수 역량](https://www.bizforms.co.kr/magazine/articles/62854)
- [Today's interviews are about critical thinking, not completion (WashU)](https://mckelveyconnect.washu.edu/blog/2026/05/13/tips-for-using-ai-tools-in-technical-interviews-todays-interviews-are-about-critical-thinking-not-completion/)
- [Why job interviews are increasingly becoming AI tests (Irish Times)](https://www.irishtimes.com/business/work/2026/07/03/job-interviews-are-becoming-ai-tests/)

## 이번 단계에서 바뀌는 것
**1) 질문:** 압박 방법 6개에 2개 추가
- **7. 사고 과정 파고들기:** "다른 선택지가 최소 두 개는 있었을 텐데, 뭐였고 왜 버렸나요?"
- **8. AI·도구 활용과 검증:** "AI가 틀렸을 가능성은 무엇으로 확인했나요? 본인이 직접 판단한 부분은?" (면접 전체에서 최대 1개)
- 그리고 **질문의 절반 이상은 판단 근거, 대안, 검증을 묻도록** 했어요.

**2) 피드백:** 새 항목 **🧠 사고 과정 점검** (답변 구조 점검 바로 아래)
| 항목 | 보는 것 |
|---|---|
| 판단 근거 | 왜 그렇게 했는지 이유를 말했나 |
| 대안 비교 | 다른 선택지를 검토하고 왜 버렸는지 말했나 |
| 검증 | 가정이나 결과를 무엇으로 확인했나 |
| 회고·적용 | 다시 하면 뭘 바꿀지, 실제로 다음에 뭐가 달라졌나 |
| AI·도구 활용 | 썼다면 어떻게 쓰고 어떻게 검증했나 (언급 없으면 ➖ 해당 없음) |

🟢 드러남 · 🟡 약함 · ⚪ 없음 · ➖ 해당 없음, 그리고 항목마다 "무엇을 한 문장 더 말하면 되는지"를 알려 줘요.

**DB는 바뀌지 않아요.** feedback이 JSON 컬럼이라 `thinking` 칸만 더 들어가요. 예전 답변에는 🧠가 안 나와요.

---

## 받을 파일 (교체)
| 파일 | 바뀐 것 |
|---|---|
| `backend\interview_service.py` | 질문 프롬프트 7·8번, 피드백 프롬프트 7) thinking, 스키마, `_check_thinking()` |
| `interview_streamlit_app.py` | `show_thinking()` 🧠 표시 |
| `tests\test_interview.py` | (선택) 테스트 2개 추가 → 전체 32 passed |

## 핵심 코드: 서버에서 한 번 더 검사 (`_check_thinking`)
```python
THINKING_ASPECTS = ("reasoning", "alternatives", "verification", "reflection", "ai_use")
THINKING_VERDICTS = ("shown", "weak", "missing", "na")

def _check_thinking(raw: dict) -> dict:
    for aspect in THINKING_ASPECTS:
        item = raw.get(aspect) or {}
        verdict = item.get("verdict") if item.get("verdict") in THINKING_VERDICTS else "missing"
        if verdict == "na" and aspect != "ai_use":
            verdict = "missing"            # '판단 근거'는 "해당 없음"이 될 수 없음
        ...
```
LLM이 판단 근거를 "해당 없음"으로 빠져나가지 못하게 막아요. AI 활용만 "해당 없음"이 될 수 있어요. AI를 안 쓴 경험도 충분히 좋은 답이니까요.

JSON Schema에서 `{aspect: {...} for aspect in THINKING_ASPECTS}`처럼 **딕셔너리 컴프리헨션**으로 같은 모양 5개를 한 번에 만든 것도 볼 만해요.

---

## 확인하기
1. **새 면접**을 시작하세요. 질문 중 절반 이상이 "다른 선택지는?", "무엇으로 확인했나요?" 같은 과정 질문인지 보세요.
2. 답변을 내면 피드백 위쪽에 **🧠 사고 과정 점검**이 나와요.
3. 일부러 "왜 그 방법을 골랐는지 + 다른 방법과 비교 + 결과를 어떻게 확인했는지"를 넣어 다시 답해 보세요. 🟢가 늘어나야 해요.

## 다음: STEP 18 꼬리질문 이어가기
피드백의 꼬리질문을 누르면 그 질문에 바로 이어서 답하는 기능이에요. "어떤 질문에서 나온 꼬리질문인지"를 저장해야 해서 **테이블에 컬럼 1개를 추가(ALTER TABLE)**해요. 이 단계를 확인하고 나면 드릴게요.
