# STEP 14. RAG 2단계: 인재상 원문 → 조각 → 임베딩 → VECTOR 저장

## 이번 단계에서 하는 일
```
companies.json / DB의 인재상 글
   │  ① 조각 내기 (항목 1개 = 조각 1개, 긴 참고글은 400자씩)
   ▼
"[카카오 인재상] Integrity: 사심 없는 판단과 행동"  ...
   │  ② 임베딩 (OpenAI text-embedding-3-small → 숫자 1536개)
   ▼
[0.012, -0.034, ...]
   │  ③ 저장 (MariaDB 11.8 VECTOR(1536) 컬럼)
   ▼
talent_chunks 테이블  ──→  ④ 검색: VEC_DISTANCE_COSINE으로 뜻이 가까운 조각 찾기
```
이번엔 **만들고 검색되는지 확인**까지만 해요. 면접 질문과 피드백에 실제로 넣는 건 STEP 15예요.

---

## 받을 파일
`step14/files/` 안의 파일을 `interview_coach` 폴더의 같은 위치에 넣으세요.

| 파일 | 새 파일? | 내용 |
|---|---|---|
| `backend\config.py` | 교체 | `EMBEDDING_MODEL`, `EMBEDDING_DIM=1536` 추가 |
| `backend\models.py` | 교체 | `Vector` 타입과 `TalentChunk` 테이블 추가 (7번째 테이블) |
| `backend\build_chunks.py` | 🆕 | 조각 만들기 + 임베딩 + 저장 스크립트 |
| `backend\rag_search.py` | 🆕 | 검색 함수 + 확인용 명령 |
| `tests\conftest.py`, `tests\test_rag.py` | 선택 | `tests` 폴더가 있을 때만 |
| `.env.example` | 참고 | 아래 한 줄만 **내 `.env`에 추가**하세요. `.env.example` 자체는 안 받아도 돼요 |

`.env`에 추가할 줄:
```
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```
(안 넣어도 기본값이 같아서 동작은 해요. 나중에 바꾸기 쉽게 적어 두는 거예요.)

---

## 핵심 코드 설명 (공부용)

### 1) `Vector` 타입: SQLAlchemy에 VECTOR를 가르치기 (`models.py`)
SQLAlchemy는 MariaDB의 VECTOR 타입을 몰라요. 그래서 직접 타입을 만들어요.

```python
class Vector(UserDefinedType):
    def get_col_spec(self, **kw):
        return f"VECTOR({self.dim})"          # CREATE TABLE에 들어갈 이름

    def bind_processor(self, dialect):        # 파이썬 리스트 → 글자 '[0.1,-0.2,...]'
        ...

    def bind_expression(self, bindvalue):     # 그 글자를 VEC_FromText(...)로 감싸기
        return func.VEC_FromText(bindvalue, type_=self)
```
이 타입 덕분에 파이썬에서는 `TalentChunk(embedding=[0.1, -0.2, ...])`처럼 리스트를 넣기만 하면 돼요. 실제로 나가는 SQL은 이렇게 돼요.
```sql
INSERT INTO talent_chunks (..., embedding) VALUES (..., VEC_FromText(?))
```

### 2) 조각에 회사 이름 붙이기 (`build_chunks.py`)
```python
f"[{company.name} 인재상] {c.name}: {c.description}"
```
조각만 따로 떼어서 프롬프트에 넣어도 어느 회사의 어떤 항목인지 알 수 있게 하려는 거예요.

### 3) 여러 번 실행해도 안전하게
회사마다 **예전 조각을 지우고 새로 넣어요.** 인재상을 고치고 다시 실행해도 중복이 생기지 않아요. 임베딩은 회사 1곳에 API 1번(조각을 한꺼번에 보냄)이에요. 19곳 전체를 돌려도 비용은 1원도 안 될 만큼 작아요.

### 4) 검색: 거리 계산은 DB가 한다 (`rag_search.py`)
```python
distance = func.VEC_DISTANCE_COSINE(TalentChunk.embedding, query_param)
select(TalentChunk.content, distance).where(회사).order_by(distance).limit(k)
```
코사인 거리가 **0에 가까울수록 뜻이 비슷**해요. 숫자 1536개끼리의 계산을 파이썬이 아니라 MariaDB가 해 줘요. 이게 11.8로 올린 이유예요.

**벡터 인덱스는 왜 안 만들었나요?** 조각이 86개뿐이라 전부 비교해도 순식간이에요. 인덱스(`VECTOR INDEX`)는 조각이 수만 개가 될 때 필요해요.

---

## 실행 순서
가상환경을 켠 상태에서 `interview_coach` 폴더에서 실행하세요.

**① 새 테이블 만들기**
```powershell
python -m backend.init_db
```
`초기화 성공: 새 회사 0곳 추가`가 나오면 정상이에요. 회사는 이미 있고, `talent_chunks` 테이블만 새로 생겨요.

**② 조각 만들고 저장하기** (OpenAI API 사용)
```powershell
python -m backend.build_chunks
```
기대 결과 (숫자는 조금 다를 수 있어요):
```
임베딩 모델: text-embedding-3-small (1536차원)
  SK하이닉스: 조각 6개
  ...
  현대자동차: 조각 6개
  ...
완료: 회사 19곳, 조각 86개 저장
```

**③ 검색해 보기**
```powershell
python -m backend.rag_search 현대자동차 "실패하고 다시 도전한 경험"
python -m backend.rag_search 우아한형제들 "빠르게 출시하고 고치기"
python -m backend.rag_search 당근 "다른 팀과 의견이 부딪힘"
```
1번 결과가 질문과 뜻이 가장 가까운 항목이어야 해요. 예를 들어 현대자동차는 "도전"이나 Hyundai Way의 "회복탄력성"이 위에 나오면 성공이에요.

**④ (선택) MariaDB에서 직접 보기**
```sql
SELECT c.name, COUNT(*) AS 조각수
FROM talent_chunks t JOIN companies c ON c.id = t.company_id
GROUP BY c.id ORDER BY c.id;

SELECT VEC_ToText(embedding) FROM talent_chunks LIMIT 1;   -- 숫자 1536개가 보임
```

**⑤ (선택) 테스트:** `pytest -q` → `23 passed`

## 오류가 나면
| 증상 | 원인 |
|---|---|
| `FUNCTION VEC_FromText does not exist` | 11.4 서버에 붙어 있음. STEP 13 확인 |
| `OPENAI_API_KEY가 없습니다` | `.env` 확인 |
| `'카카오' 회사를 찾을 수 없습니다` | 회사 이름 오타. 띄어쓰기까지 companies.json과 같아야 함 |
| 검색 결과가 0개 | ②를 아직 안 했거나 실패함 |

③의 결과를 보내 주세요. 다음 STEP 15에서는 이 검색 결과를 면접 질문과 피드백 프롬프트에 근거로 넣어요.
