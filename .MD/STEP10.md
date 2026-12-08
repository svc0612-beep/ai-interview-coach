# STEP 10. 연습용 회사 5곳 → 실제 회사 19곳으로 바꾸기

## 이번 단계에서 받을 파일 (3개, 테스트 파일은 선택)
`step10/files/` 폴더 안의 파일만 받으면 됩니다. PC의 같은 위치에 덮어쓰세요.

| 받을 파일 | PC에 넣을 위치 (`C:\Users\svc06\OneDrive\Desktop\interview_coach\` 아래) | 무엇이 바뀌었나 |
|---|---|---|
| `files/data/companies.json` | `data\companies.json` | 예시 회사 5곳 → 실제 회사 19곳 (통째로 교체) |
| `files/backend/interview_repo.py` | `backend\interview_repo.py` | 회사 목록에서 예시 회사 숨기기 (3줄) |
| `files/interview_streamlit_app.py` | `interview_streamlit_app.py` | 출처 표시 방법 바꾸기 |
| (선택) `files/tests/test_interview.py` | `tests\test_interview.py` | 회사 수 5 → 19 (1줄). PC에 `tests` 폴더가 있을 때만 |

**받을 필요 없는 파일:** `step10` 폴더의 `.md` 정리 파일들(대기업/IT 인재상 정리, 붙여넣기 양식, MariaDB 업그레이드 안내)과 `01_setup.sql`은 읽기용입니다. PC에 넣지 않아도 됩니다.

> 주의: `interview_streamlit_app.py`는 STEP 9 내용이 들어간 최신본입니다. STEP 9를 아직 안 넣었다면, 파일을 통째로 덮어쓰지 말고 아래 "바뀐 코드"만 직접 고쳐 주세요. 공부에도 그게 더 좋아요.

---

## 바뀐 코드 (직접 고치고 싶을 때)

### 1) `backend/interview_repo.py`의 `list_companies()`
```python
def list_companies() -> list[dict]:
    with session_scope() as session:
        # 예전 연습용 예시 회사(is_sample=True)는 목록에서 숨깁니다.
        # DB에서 지우지 않으므로, 예시 회사로 했던 지난 면접 기록은 그대로 볼 수 있습니다.
        rows = session.scalars(
            select(Company).where(Company.is_sample.is_(False)).order_by(Company.id)
        ).all()
        return [{"id": c.id, "name": c.name, "industry": c.industry, "is_sample": c.is_sample}
                for c in rows]
```
**왜 지우지 않고 숨기나요?** 예시 회사로 했던 면접 기록(interview_sessions)이 그 회사를 외래키로 가리키고 있어서, 회사를 지우면 기록도 지워야 합니다. 숨기는 쪽이 안전합니다.

`.is_(False)`는 SQL의 `WHERE is_sample IS FALSE`가 됩니다. `== False`로 써도 동작하지만, 파이썬 검사 도구가 경고를 내서 `.is_()`를 씁니다.

### 2) `interview_streamlit_app.py`: 출처 표시
`def company_screen():` **바로 위에** 함수를 하나 추가합니다.
```python
def source_text(source_url: str, collected_at: str) -> str:
    """출처를 3가지 경우로 나눠 보여 줍니다.
    - 빈 문자열: 공식 인재상이 아닌 요약 자료 (삼성전자, 현대자동차)
    - https 주소: 채용 페이지 링크
    - 그 밖의 글: 보고서 이름 (예: 2023 카카오 ESG 리포트 p.4)
    """
    if not source_url:
        return "⚠️ 공식 인재상 아님 · 요약 자료 기준 (출처 미기재)"
    if source_url.startswith("http"):
        return f"출처: [{source_url}]({source_url}) · 수집일: {collected_at}"
    return f"출처: {source_url} (보고서) · 수집일: {collected_at}"
```
그리고 `company_screen()` 안의 인재상 목록 부분을 이렇게 바꿉니다. 같은 출처가 항목마다 반복되던 것을 맨 위에 한 번만 보여 줍니다.
```python
    st.subheader(f"{company['name']}의 인재상 ({len(company['criteria'])}개)")
    criteria = company["criteria"]
    if criteria:
        st.caption(source_text(criteria[0]["source_url"], criteria[0]["collected_at"]))
    for c in criteria:
        st.markdown(f"**{c['name']}** — {c['description']}")
```
`[글자](주소)`는 마크다운 링크 문법이라, 주소를 누르면 새 탭에서 열립니다.

### 3) `tests/test_interview.py`
```python
    assert len(companies) == 19                    # 실제 회사 19곳
```

---

## companies.json에서 알아둘 것
- **설명이 없는 항목**(CJ, NHN, 메가존, LG에너지솔루션, 가비아 일부, 삼성물산 일부): 설명 칸에 `(회사가 공개한 설명 없음. 키워드의 일반적인 뜻으로 판단)`이라고 적었습니다. 이 글이 그대로 LLM에 들어가서, 회사가 하지 않은 설명을 지어내지 않고 키워드 뜻으로 질문을 만들게 됩니다. 코드 수정 없이 데이터로 해결한 방법입니다.
- **삼성전자, 현대자동차**: `source_url`이 `""`(빈 문자열)입니다. 화면에 "공식 인재상 아님"이 뜹니다.
- **카카오, NHN**: `source_url`에 주소 대신 보고서 이름이 들어 있습니다.
- **`reference_text`**: 현대자동차 Hyundai Way 10가지 등 6곳에 들어 있습니다. 지금 `init_db.py`는 이 칸을 읽지 않습니다. 다음 RAG 단계에서 참고글로 씁니다.
- 카카오페이는 항목 이름이 없어서 뺐습니다.

---

## 실행 순서 (직접 해 보세요)
가상환경을 켠 상태로, `interview_coach` 폴더에서 실행합니다.

**① DB에 19곳 넣기**
```
python -m backend.init_db
```
기대 결과: `초기화 성공: 새 회사 19곳 추가`
(MariaDB 11.8로 새로 설치했다면 테이블도 이때 함께 만들어집니다.)
다시 실행하면 `새 회사 0곳 추가`가 나와야 정상입니다. 같은 이름이 있으면 건너뛰기 때문입니다.

**② 테스트 (PC에 `tests` 폴더가 있을 때만)**
```
pytest -q
```
기대 결과: `12 passed`. 테스트 파일은 아직 따로 드리지 않았으니, 폴더가 없으면 이 단계는 건너뛰세요.

**③ 화면 확인**: 터미널 2개에서 평소처럼 실행합니다.
```
uvicorn backend.main:app --reload --port 9100
streamlit run interview_streamlit_app.py --server.port 8502
```
확인할 것 3가지:
1. 회사 목록에 예시 회사(한빛모빌리티 등)가 없고 19곳이 보이는지
2. 삼성전자를 고르면 "⚠️ 공식 인재상 아님"이, 카카오를 고르면 "(보고서)"가 보이는지
3. CJ처럼 키워드만 있는 회사로 면접을 시작해도 질문이 잘 나오는지

## MariaDB에서 직접 확인하고 싶다면 (선택)
```sql
SELECT c.name, COUNT(t.id) AS 항목수
FROM companies c JOIN talent_criteria t ON t.company_id = c.id
WHERE c.is_sample = 0
GROUP BY c.id ORDER BY c.id;
```
19줄이 나오면 됩니다.

결과나 오류를 알려 주세요. 다음은 RAG 단계(인재상 글을 쪼개서 임베딩하고 VECTOR로 저장)입니다. MariaDB 11.8 업그레이드가 끝나 있어야 합니다.
