# 🎯 AI 면접 코치 (AI Interview Coach)

> 실제 기업의 **인재상**을 근거로 압박면접 질문을 만들고, 답변을 **인재상 항목별로** 평가해 주는 취업 준비생용 모의면접 서비스

FastAPI · Streamlit · SQLAlchemy 2.0 ORM · MariaDB 11.8 (VECTOR) · OpenAI API (Responses / Embeddings / Realtime)

---

## 목차

1. [프로젝트 소개](#1-프로젝트-소개)
2. [주요 기능](#2-주요-기능)
3. [기능별 동작 방식](#3-기능별-동작-방식)
4. [시스템 구조](#4-시스템-구조)
5. [DB 설계](#5-db-설계)
6. [API 명세](#6-api-명세)
7. [폴더 구조](#7-폴더-구조)
8. [설치와 실행](#8-설치와-실행)
9. [테스트](#9-테스트)
10. [설계에서 신경 쓴 점](#10-설계에서-신경-쓴-점)
11. [한계](#11-한계)
12. [앞으로 할 일](#12-앞으로-할-일)

---

## 1. 프로젝트 소개

### 만든 이유

취업 준비를 하면서 모의면접 도구를 써 보면 대부분 이런 문제가 있었습니다.

- **어느 회사에나 나올 법한 질문**만 나온다. ("협업 경험을 말해 주세요")
- 피드백이 **"좋은 답변입니다. 더 구체적으로 말해 보세요"** 수준에서 끝난다.
- 그 회사가 실제로 어떤 사람을 원하는지(**인재상**)와 내 답변이 어떻게 연결되는지 알려 주지 않는다.

그래서 **회사가 직접 공개한 인재상**을 질문과 평가의 기준으로 삼는 면접 코치를 만들었습니다.

### 핵심 아이디어

| 일반 모의면접 | AI 면접 코치 |
|---|---|
| 공통 질문 | 회사 인재상 항목마다 **그 항목을 검증하는 압박 질문** |
| 총평 한 줄 | 인재상 항목마다 **충분 / 보완 필요 / 안 보임** 판정 + **답변 속 근거 문장** |
| "더 구체적으로" | **이 답변에서 정확히 어디를 어떻게** 고칠지 + 고쳐 쓴 예시 답변 |
| 일회성 | 같은 질문 **다시 답하기**, **꼬리질문** 이어가기, 회사별 **준비도** 누적 |

### 데이터

- 대기업과 IT 기업 **19곳**의 인재상을 각 회사 채용 페이지에서 직접 모아 `data/companies.json`에 정리했습니다.
- 인재상 항목마다 **출처 URL과 수집일**을 함께 저장하고, 화면에도 출처를 보여 줍니다.
- 회사가 인재상 설명을 공개하지 않은 항목은 설명을 지어내지 않도록 프롬프트에서 막았습니다.

---

## 2. 주요 기능

| 기능 | 한 줄 설명 |
|---|---|
| 🏢 회사 선택 | 실제 기업 19곳 중 하나를 고르면 인재상 항목과 출처가 보입니다 |
| 🔥 압박면접 질문 | 인재상 항목마다 날카로운 질문 1개씩 (8가지 압박 기법) |
| 📚 RAG | 인재상 원문과 회사 참고 글을 임베딩해 MariaDB VECTOR로 검색, 질문과 피드백의 근거로 사용 |
| ✅ 항목별 피드백 | 인재상 항목마다 판정 + 근거 인용 + 구체적인 조언 |
| ✍️ 고쳐 쓴 답변 | 내 답변의 사실만으로 다시 쓴 예시 답변 (빠진 내용은 빈칸 질문으로) |
| 🧠 사고 과정 피드백 | 판단 근거, 대안 비교, 검증, 회고, AI 활용 5가지 점검 |
| 🔁 꼬리질문 | 피드백의 꼬리질문을 버튼 하나로 "답할 질문"으로 만들어 최대 3단계까지 |
| 🔄 다른 질문 받기 | 같은 인재상 항목으로 겹치지 않는 새 질문 |
| 🎤 실시간 받아쓰기 | 말하는 동안 글자가 바로 나타나는 마이크 답변 (OpenAI Realtime API) |
| 🗣️ 말하기 피드백 | 군말 횟수, 말 속도, 면접에 안 맞는 말투 |
| 🔤 맞춤법 검사 | 틀린 곳 목록 + 한 번에 고치기 |
| 📊 회사별 준비도 | 인재상 항목마다 최근 판정을 모아 "다음에 연습할 항목" 추천 |
| 🔑 로그인 없는 접근 코드 | 회원가입 없이 무작위 코드 하나로 내 기록 보관, 쿠키로 기억, QR로 폰에서 이어 하기 |

---

## 3. 기능별 동작 방식

### 3-1. RAG: 인재상 원문 검색

인재상 항목만으로는 질문이 밋밋해서, 회사의 행동 원칙이나 미션 같은 **참고 글**도 함께 씁니다.

```
data/companies.json
   │  python -m backend.build_chunks
   ▼
① 조각 만들기   인재상 항목 1개 = 조각 1개 (kind=criterion)
                참고 글(reference_text)은 문장 단위로 400자 안쪽으로 자름 (kind=reference)
                조각 앞에 "[회사명 인재상]" 을 붙여 조각만 봐도 어느 회사인지 알게 함
② 임베딩       text-embedding-3-small (1536차원), 회사마다 API 1번 호출로 묶어서 보냄
③ 저장         talent_chunks 테이블의 VECTOR(1536) 컬럼
                그 회사의 예전 조각을 지우고 다시 넣어서, 여러 번 실행해도 중복 없음
```

검색은 MariaDB 11.8의 벡터 함수로 DB 안에서 합니다.

```sql
SELECT content, source, VEC_DISTANCE_COSINE(embedding, VEC_FromText('[...]')) AS distance
FROM talent_chunks
WHERE company_id = ?
ORDER BY distance
LIMIT 3;
```

- **질문 만들 때**: 회사 이름과 인재상 항목 이름으로 참고 글(`kind=reference`) 3개를 찾아 프롬프트에 넣습니다. 질문 중 최소 2개는 참고 자료의 표현을 그대로 인용하도록 합니다.
- **피드백 만들 때**: "질문 + 내 답변"과 뜻이 가까운 조각 3개를 찾습니다. 거리 0.8보다 먼 조각은 관련 없다고 보고 버립니다. 찾은 자료는 `company_fit`(이 회사 면접관이 어떻게 볼지)의 근거 `[자료n]`이 됩니다.
- **실패해도 면접은 계속**: 임베딩 API나 DB 검색이 실패하면 `safe_search()`가 빈 목록을 돌려주고, RAG 없이 진행합니다. RAG는 "있으면 더 좋은 근거"이기 때문입니다.
- SQLAlchemy에는 MariaDB VECTOR 타입이 없어서 `UserDefinedType`으로 `Vector` 타입을 직접 만들었습니다. 파이썬 리스트를 `'[0.1,-0.2,...]'` 글자로 바꾸고 `VEC_FromText()`로 감싸 DB에 보냅니다.

### 3-2. 압박면접 질문 만들기

`interview_service.generate_questions()` 가 인재상 항목마다 질문을 정확히 1개씩 만듭니다.
프롬프트에는 8가지 압박 기법을 정해 두고, 항목마다 1~2개를 섞도록 했습니다.

1. 전제 깨기 2. 숫자와 근거 요구 3. 불편한 양자택일 4. 반대편 시점 5. 회사 기준 들이대기 6. 약점 정면 질문 7. 사고 과정 파고들기 8. AI·도구 활용과 검증

- "무엇을 했는지"만 묻지 않고 **"왜", "증거는", "대가는"** 중 하나를 반드시 함께 묻게 합니다.
- **사람이 아니라 주장과 경험을 공격**하도록 하고, 외모·나이·성별·학교·가족·건강 같은 질문은 금지했습니다.
- 응답은 **Structured Outputs (JSON Schema)** 로 받아서 항상 `[{criterion_id, question_text}]` 모양이 보장됩니다.

### 3-3. 인재상 항목별 피드백

답변 1번에 LLM 호출은 **1번**입니다. 모든 인재상 항목을 한 번에 평가해서 비용을 줄였습니다.
LLM이 돌려주는 JSON에는 다음이 들어 있습니다.

| 필드 | 내용 |
|---|---|
| `first_impression` | 면접관이 답을 들은 직후의 솔직한 인상 2문장 |
| `star` | 상황·역할·행동·결과(STAR)가 구체적으로 있는지 true/false |
| `criteria` | 인재상 항목마다 `verdict`(strong / needs_work / missing), `quote`(근거 문장), `advice` |
| `rewritten_answer` | 고쳐 쓴 예시 답변 |
| `follow_up_questions` | 가장 약한 곳을 파고드는 꼬리질문 2개 |
| `next_practice` | 다음에 딱 하나만 고칠 점 |
| `company_fit` | RAG 자료 기준으로 이 회사 면접관이 어떻게 볼지 |
| `thinking` | 사고 과정 5가지 판정 |

**LLM 결과를 그대로 믿지 않습니다.** 서버의 `check_feedback()`이 한 번 더 검사합니다.

1. 판정 값은 strong / needs_work / missing 셋만 허용
2. 근거 문장(`quote`)이 **실제 답변에 없으면 버림** (LLM이 지어낸 근거 차단)
3. 근거 문장이 없는데 strong이면 **needs_work로 낮춤** (근거 없는 칭찬 차단)
4. LLM이 빠뜨린 항목은 missing으로 채움
5. 이번 질문이 노린 항목(target)을 맨 앞에 배치

화면에서는 근거 문장을 내 답변 안에 색으로 표시해서, 어느 문장 때문에 그런 판정이 나왔는지 바로 보입니다.

### 3-4. 고쳐 쓴 답변

"모범 답안"을 지어내면 본인 경험이 아닌 답을 외우게 됩니다. 그래서 규칙을 정했습니다.

- 지원자 답변에 있는 **사실만** 쓰고, 순서(상황 → 역할 → 행동과 이유 → 결과)와 표현만 다듬기
- 없는 행동, 성과, 배운 점은 추가 금지
- 빠진 내용은 **빈칸**으로 남기되, 빈칸 안에는 사실이 아니라 **지원자가 답할 질문**을 쓰기
  - 좋은 예: `[직접 채우기: 정산 차이는 얼마였고, 원인을 찾은 뒤 어떻게 바뀌었나요?]`
  - 나쁜 예: `[결과: 문제를 해결해 신뢰를 지켰습니다]`

### 3-5. 사고 과정 피드백

요즘 면접은 정답보다 **답에 이르는 과정**을 봅니다. 답변마다 다섯 가지를 점검합니다.

| 항목 | 보는 것 |
|---|---|
| reasoning (판단 근거) | 왜 그렇게 했는지 이유를 말했는가 |
| alternatives (대안 비교) | 다른 선택지를 검토하고 왜 버렸는지 말했는가 |
| verification (검증) | 가정이나 결과를 무엇으로 확인했는가 |
| reflection (회고·적용) | 다시 한다면 무엇을 바꿀지, 실제로 무엇이 달라졌는가 |
| ai_use (AI·도구 활용) | AI를 썼다면 결과를 어떻게 검증했는가 (언급이 없으면 해당 없음) |

판정은 shown / weak / missing / na 이고, `na`(해당 없음)는 `ai_use`에만 허용하도록 서버에서 검사합니다.

### 3-6. 다시 답하기와 다른 질문 받기

- 같은 질문에 다시 답하면 `attempt_no`가 1, 2, 3...으로 늘어나고 **예전 답변과 피드백은 모두 남습니다.** 이전 시도와 비교할 수 있습니다.
- **다른 질문 받기**: 같은 인재상 항목으로, 이전 질문들과 겹치지 않는 새 질문을 만듭니다.
  - 아직 답하지 않은 질문이면 글만 바꿉니다. (잃을 기록이 없으므로)
  - 이미 답한 질문이면 예전 질문과 피드백은 그대로 두고 **새 질문을 추가**합니다. 피드백은 "그 질문"에 대한 평가이기 때문입니다.

### 3-7. 꼬리질문 (parent_question_id)

피드백에 나온 꼬리질문을 버튼 하나로 **답할 수 있는 질문**으로 만듭니다.

- 꼬리질문도 `interview_questions` 테이블에 저장하고, `parent_question_id`로 어느 질문에서 나왔는지 이어 줍니다. (본 질문은 NULL)
- 그래서 `본 질문 → 꼬리 1 → 꼬리 2 → 꼬리 3` 처럼 **트리**가 됩니다. 최대 깊이는 3단계입니다.
- 이 API는 **LLM을 부르지 않습니다.** 대신 서버가 검사합니다.
  - 그 질문의 **마지막 피드백에 실제로 있는 꼬리질문**만 허용 (아무 글이나 질문으로 넣지 못하게)
  - 이미 만든 꼬리질문이면 기존 id를 돌려줌 (버튼을 두 번 눌러도 중복 없음)
- 꼬리질문도 같은 인재상 항목(`criterion_id`)을 이어받아서, 준비도 계산에 그대로 들어갑니다.

### 3-8. 실시간 마이크 받아쓰기

말하는 동안 글자가 바로 화면에 나타납니다. "녹음 후 변환"이 아니라 **실시간 받아쓰기**입니다.

```
브라우저 (마이크)  ⇄ WebSocket ⇄  FastAPI /ws/transcribe  ⇄ WebSocket ⇄  OpenAI Realtime API
   PCM16 24kHz                       API 키는 서버에만                      gpt-4o-transcribe
```

- **왜 FastAPI가 중간에 있나**: 브라우저가 OpenAI에 직접 붙으면 API 키를 브라우저에 줘야 합니다. 그래서 브라우저는 우리 서버에만 붙고, 서버가 `.env`의 키로 대신 연결하는 **중계(프록시)** 구조로 만들었습니다.
- 브라우저 쪽은 Streamlit 커스텀 컴포넌트(`realtime_mic.py`) 안의 JavaScript가 담당합니다. `AudioWorklet`으로 마이크 소리를 24kHz PCM16으로 바꿔 약 0.1초마다 보냅니다.
- OpenAI의 `server_vad`가 말이 잠깐 멈추면 문장을 끊어 줍니다. 확정 전 글자는 흐리게, 확정된 글자는 진하게 보입니다.
- 브라우저 WebSocket은 헤더를 붙일 수 없어서, 접근 코드는 주소의 `?code=`로 확인합니다. 틀리면 4401로 연결을 닫습니다.
- 한 번 연결은 최대 5분으로 제한해 비용을 보호합니다.

### 3-9. 맞춤법 검사

- LLM은 **"틀린 부분 → 고친 말" 목록만** 만듭니다. 고친 글 전체는 **서버가 직접** 만듭니다. LLM이 문장을 통째로 다시 쓰면 내용이 바뀔 수 있기 때문입니다.
- 원문에 없는 교정, 고친 게 없는 교정, 길이가 크게 달라지는 교정(맞춤법이 아니라 문장을 바꾼 것)은 서버가 버립니다.
- DB에는 저장하지 않습니다.

### 3-10. 말하기 피드백 (마이크로 답했을 때만)

| 항목 | 누가 계산하나 | 방법 |
|---|---|---|
| 군말 횟수 ("음", "어", "그러니까"...) | **서버** | 정규식으로 단독 군말만 셈 ("그"가 "그때"에 걸리지 않게) |
| 말 속도 | **서버** | 1분당 글자 수 (200 미만 느림, 380 초과 빠름) |
| 면접에 안 맞는 말투, 반복, 문장 끝맺음 | LLM | 받아쓴 글에서 최대 4곳 + 바꿀 말 |

숫자로 셀 수 있는 것은 서버가 직접 셉니다. LLM은 숫자를 잘 틀리기 때문입니다.
LLM이 인용한 문장도 받아쓴 글에 진짜 있는지 서버가 확인합니다.

### 3-11. 회사별 준비도

내가 연습한 회사마다 인재상 항목별 **가장 최근 판정**을 모아 보여 줍니다.

- **LLM을 쓰지 않고** DB 집계(JOIN + GROUP BY)와 파이썬 계산만 합니다.
- 그 항목을 **목표로 한 질문**(꼬리질문 포함)의 답변만 셉니다. 다른 항목을 노린 질문에서 덤으로 받은 판정은 세지 않습니다.
- 다음에 연습할 항목을 하나 추천합니다: 안 해 본 항목 → 안 보임 → 보완 필요 순서.

### 3-12. 로그인 없는 접근 코드 (쿠키 · QR)

면접 답변에는 개인 경험이 많이 들어갑니다. 그래서 **이메일, 비밀번호, 이름을 아예 받지 않습니다.**

```
첫 방문 ─▶ POST /api/access/new ─▶ secrets.token_urlsafe(32) 로 코드 생성
                                    DB에는 SHA-256 해시만 저장, 원문은 화면에 한 번만
매 요청 ─▶ X-Access-Code 헤더 ─▶ 해시해서 coach_learners에서 learner_id 찾기 (없으면 401)
```

- 코드 찾는 순서: ① 주소의 `?code=` → ② 브라우저 쿠키 `coach_code` (1년) → ③ 둘 다 없으면 새로 발급
- 그래서 `localhost:8502`만 쳐서 들어와도 예전 기록이 이어집니다.
- 사이드바의 **📱 QR**을 폰으로 찍으면 같은 기록이 폰에서 열립니다.
- 모든 API는 `Depends(current_learner)`로 코드를 확인하고, **그 사람의 데이터만** 다룹니다. 남의 질문 id를 넣으면 404가 납니다.
- 대신 코드를 잃으면 기록을 복구할 수 없습니다. (화면에서 즐겨찾기를 안내합니다)

---

## 4. 시스템 구조

### 전체 구조

```mermaid
flowchart LR
    User["사용자 브라우저<br/>(PC / 폰)"]

    subgraph FE["Streamlit :8502"]
        UI["interview_streamlit_app.py<br/>회사 선택 · 면접 · 피드백 · 준비도"]
        MIC["realtime_mic.py<br/>마이크 컴포넌트 (JS)"]
    end

    subgraph BE["FastAPI :9100"]
        ACC["access.py<br/>접근 코드"]
        API["interview_api.py<br/>면접 API"]
        RT["realtime_api.py<br/>WebSocket 중계"]
        SVC["interview_service.py<br/>질문 · 피드백 프롬프트"]
        CHK["answer_check.py<br/>맞춤법 · 말하기"]
        RAG["rag_search.py<br/>벡터 검색"]
        REPO["interview_repo.py<br/>ORM 저장소"]
    end

    subgraph DB["MariaDB 11.8 :3307"]
        T1[("면접 테이블<br/>sessions · questions · answers")]
        T2[("talent_chunks<br/>VECTOR(1536)")]
    end

    subgraph AI["OpenAI API"]
        LLM["Responses API<br/>gpt-4.1-mini"]
        EMB["Embeddings<br/>text-embedding-3-small"]
        RTA["Realtime API<br/>gpt-4o-transcribe"]
    end

    User --> UI
    UI -- "REST + X-Access-Code" --> API
    UI --> ACC
    MIC -- "WebSocket ?code=" --> RT
    API --> SVC & CHK & RAG & REPO
    SVC --> LLM
    CHK --> LLM
    RAG --> EMB
    RAG --> T2
    REPO --> T1
    RT --> RTA
```

### 답변 제출 흐름

```mermaid
sequenceDiagram
    participant U as 사용자
    participant S as Streamlit
    participant F as FastAPI
    participant D as MariaDB
    participant O as OpenAI

    U->>S: 답변 입력 (텍스트 또는 마이크)
    S->>F: POST /api/interview/questions/{id}/answers
    F->>D: 접근 코드 해시로 learner 확인, 내 질문인지 확인
    F->>O: 질문+답변 임베딩
    F->>D: VEC_DISTANCE_COSINE 으로 회사 자료 3개 검색
    F->>O: 피드백 요청 (JSON Schema, 1번 호출)
    F->>F: check_feedback() 으로 인용문 · 판정 검사
    opt 마이크로 답한 경우
        F->>O: 말하기 습관 평가
        F->>F: 군말 횟수 · 말 속도는 서버가 직접 계산
    end
    F->>D: interview_answers 에 attempt_no 와 함께 저장
    F-->>S: 피드백 JSON
    S-->>U: 요약 · 항목별 · 사고 과정 · 근거 · 말하기 탭
```

### 기술 스택

| 영역 | 사용 기술 | 고른 이유 |
|---|---|---|
| 백엔드 | FastAPI, Pydantic | 요청 검증, 의존성 주입(`Depends`)으로 인증 처리, WebSocket 지원 |
| 화면 | Streamlit + 커스텀 컴포넌트 | 파이썬만으로 빠르게 화면 구성, 마이크만 JS로 보완 |
| ORM | SQLAlchemy 2.0 (`Mapped`, `mapped_column`) | 타입 힌트 기반 모델, 테스트에서 SQLite로 교체 가능 |
| DB | MariaDB 11.8 | 관계형 데이터와 **벡터 검색을 한 DB에서** (별도 벡터 DB 없음) |
| LLM | OpenAI gpt-4.1-mini (Responses API + Structured Outputs) | 정해진 JSON 모양을 보장받아 서버 검사가 쉬움 |
| 임베딩 | text-embedding-3-small (1536차원) | 저렴하고 한국어 검색 품질 충분 |
| 음성 | OpenAI Realtime API (gpt-4o-transcribe) | 말하는 동안 실시간 받아쓰기 |
| 테스트 | pytest, httpx(TestClient) | MariaDB·OpenAI 없이 SQLite + 가짜 LLM으로 실행 |

---

## 5. DB 설계

테이블 7개를 SQLAlchemy ORM으로 정의했습니다. (`backend/models.py`)

```mermaid
erDiagram
    coach_learners ||--o{ interview_sessions : "has"
    companies ||--o{ talent_criteria : "has"
    companies ||--o{ talent_chunks : "has"
    companies ||--o{ interview_sessions : "for"
    interview_sessions ||--o{ interview_questions : "has"
    talent_criteria ||--o{ interview_questions : "targets"
    interview_questions ||--o{ interview_questions : "follow-up"
    interview_questions ||--o{ interview_answers : "has"

    coach_learners {
        int id PK
        string access_code_hash UK "SHA-256"
        string nickname
        datetime created_at
    }
    companies {
        int id PK
        string name UK
        string industry
        bool is_sample
    }
    talent_criteria {
        int id PK
        int company_id FK
        int order_no
        string name
        text description
        string source_url
        string collected_at
    }
    talent_chunks {
        int id PK
        int company_id FK
        int chunk_no
        string kind "criterion / reference"
        text content
        string source
        vector embedding "VECTOR(1536)"
    }
    interview_sessions {
        int id PK
        int learner_id FK
        int company_id FK
        datetime created_at
    }
    interview_questions {
        int id PK
        int session_id FK
        int criterion_id FK
        int order_no
        text question_text
        int parent_question_id FK "NULL = 본 질문"
    }
    interview_answers {
        int id PK
        int question_id FK
        int attempt_no
        text answer_text
        json feedback
        datetime created_at
    }
```

| 테이블 | 설명 |
|---|---|
| `coach_learners` | 로그인 없는 사용자. 접근 코드 원문은 저장하지 않고 **해시만** 저장 |
| `companies` | 회사. `is_sample=True`면 테스트용 예시 회사 |
| `talent_criteria` | 인재상 항목 1개 = 1행. **출처 URL과 수집일** 필수 |
| `talent_chunks` | RAG용 원문 조각과 임베딩 (`VECTOR(1536)`) |
| `interview_sessions` | 모의면접 1회 |
| `interview_questions` | 인재상 항목마다 질문 1개. 꼬리질문은 `parent_question_id`로 부모 질문을 가리킴 (자기 참조) |
| `interview_answers` | 답변 1회 + 피드백. 다시 답하면 `attempt_no` 증가 |

**설계 포인트**

- `feedback`을 **JSON 컬럼**으로 두었습니다. 사고 과정, 말하기 피드백 같은 항목을 나중에 추가해도 테이블 구조(ALTER)를 바꾸지 않아도 됩니다.
- 자주 쓰는 조회에 맞춰 인덱스를 두었습니다: `(learner_id, id)`, `(question_id, attempt_no)`, `company_id`.
- 외래 키에 이름을 붙여(`fk_question_parent` 등) 오류 메시지만 보고 어느 관계 문제인지 알 수 있게 했습니다.

---

## 6. API 명세

FastAPI 서버(`:9100`)를 켜면 `http://127.0.0.1:9100/docs` 에서 Swagger 문서로 직접 호출해 볼 수 있습니다.
`/api/access/new`와 `/api/health`를 뺀 모든 API는 **`X-Access-Code` 헤더**가 필요합니다.

### 접근 코드 · 상태

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/health` | 서버 상태 확인 |
| POST | `/api/access/new` | 접근 코드 발급 (원문은 이 응답에서만 볼 수 있음) |
| GET | `/api/access/me` | 코드가 유효한지 확인 |

### 면접

| 메서드 | 경로 | 설명 | LLM |
|---|---|---|---|
| GET | `/api/interview/companies` | 회사 목록 | - |
| GET | `/api/interview/companies/{company_id}` | 회사 + 인재상 (출처, 수집일) | - |
| GET | `/api/interview/companies/{company_id}/references` | 질문에 참고한 회사 자료 조각 | - |
| POST | `/api/interview/sessions` | 면접 시작: 인재상마다 질문 생성 후 저장 | ✅ |
| GET | `/api/interview/sessions` | 내 면접 목록 | - |
| GET | `/api/interview/sessions/{session_id}` | 질문, 답변, 피드백 복원 | - |
| POST | `/api/interview/questions/{question_id}/answers` | 답변 제출 → 항목별 피드백 | ✅ |
| POST | `/api/interview/questions/{question_id}/regenerate` | 같은 항목으로 다른 질문 받기 | ✅ |
| POST | `/api/interview/questions/{question_id}/follow-ups` | 꼬리질문을 답할 질문으로 만들기 | - |
| POST | `/api/interview/spellcheck` | 맞춤법 검사 (저장 안 함) | ✅ |
| GET | `/api/interview/readiness` | 회사별 준비도 (DB 집계) | - |

### 실시간 받아쓰기

| 프로토콜 | 경로 | 설명 |
|---|---|---|
| WebSocket | `/ws/transcribe?code=접근코드` | 브라우저 → PCM16 소리 / 서버 → `{"type": "delta" \| "done" \| "error", "text": ...}` |

### 요청 예시

```json
POST /api/interview/questions/12/answers
X-Access-Code: (발급받은 코드)

{
  "answer_text": "동아리에서 처음 앱을 만들었을 때...",
  "spoken_text": "음 동아리에서 어 처음 앱을...",
  "speech_seconds": 74.5
}
```

- `answer_text`: 10~2000자 (비용 보호를 위해 서버에서 길이 제한)
- `spoken_text`, `speech_seconds`: 마이크로 답했을 때만. 있으면 말하기 피드백이 추가됩니다.

### 오류 처리

오류를 `main.py`의 예외 처리기 한 곳에서 HTTP 응답으로 바꿉니다.

| 상황 | 상태 코드 |
|---|---|
| 접근 코드 없음 / 틀림 | 401 |
| 없는 데이터, 남의 데이터 | 404 |
| 요청 형식 오류 (길이 등) | 422 |
| OpenAI 키·한도·통신 오류 | 502 |
| DB 오류, 설정 오류 | 503 |

---

## 7. 폴더 구조

```
interview_coach/
├── backend/
│   ├── main.py               # FastAPI 앱, 라우터 등록, 예외 처리기
│   ├── config.py             # .env 읽기 (모델 이름, DB 접속 정보, 길이 제한)
│   ├── db.py                 # SQLAlchemy 엔진, session_scope() (commit/rollback)
│   ├── models.py             # ORM 모델 7개 + MariaDB Vector 타입
│   ├── schemas.py            # 요청 본문 검사용 Pydantic 모델
│   ├── init_db.py            # 테이블 생성 + 회사/인재상 데이터 입력
│   ├── access.py             # 접근 코드 발급·확인 (해시)
│   ├── interview_api.py      # 면접 API 11개
│   ├── interview_repo.py     # DB 저장/조회 (소유권 확인, 꼬리질문, 준비도 집계)
│   ├── interview_service.py  # 질문·피드백 프롬프트, JSON Schema, 결과 검사
│   ├── answer_check.py       # 맞춤법 검사, 말하기 피드백
│   ├── build_chunks.py       # RAG 조각 만들기 + 임베딩 저장
│   ├── rag_search.py         # 벡터 검색 (VEC_DISTANCE_COSINE)
│   └── realtime_api.py       # 실시간 받아쓰기 WebSocket 중계
├── data/
│   └── companies.json        # 회사 19곳 인재상 (출처 URL, 수집일, 참고 글)
├── scripts/                  # 단계별 확인용 스크립트 (check_repo, check_service, check_session)
├── tests/                    # pytest (SQLite + 가짜 LLM)
├── interview_streamlit_app.py  # Streamlit 화면
├── realtime_mic.py           # 실시간 마이크 컴포넌트 (JavaScript 포함)
├── 02_add_parent_question.sql  # 꼬리질문 컬럼 추가용 SQL (기존 DB용)
├── .env.example              # 환경 변수 예시 (.env는 올리지 않음)
├── requirements.txt
└── pytest.ini
```

---

## 8. 설치와 실행

> Windows + PowerShell 기준입니다. Python 3.13에서 개발했습니다.

### 8-1. 준비물

- Python 3.11 이상
- **MariaDB 11.8** (벡터 기능은 11.7부터 있습니다. 이 프로젝트는 포트 **3307**을 씁니다)
- OpenAI API 키

### 8-2. 코드 받기와 패키지 설치

```powershell
git clone https://github.com/svc0612-beep/ai-interview-coach.git
cd ai-interview-coach
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 8-3. 환경 변수

```powershell
Copy-Item .env.example .env
```

`.env`를 열어 값을 채웁니다. **`.env`는 절대 GitHub에 올리지 마세요.** (`.gitignore`에 들어 있습니다)

| 키 | 설명 | 기본값 |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI API 키 | (필수) |
| `OPENAI_MODEL` | 질문·피드백 모델 | `gpt-4.1-mini` |
| `OPENAI_REALTIME_TRANSCRIBE_MODEL` | 실시간 받아쓰기 모델 | `gpt-4o-transcribe` |
| `OPENAI_EMBEDDING_MODEL` | 임베딩 모델 (1536차원이어야 함) | `text-embedding-3-small` |
| `MARIADB_HOST` | DB 주소 | `127.0.0.1` |
| `MARIADB_PORT` | DB 포트 | `3307` |
| `MARIADB_USER` | DB 사용자 | `llm_lab_user` |
| `MARIADB_PASSWORD` | DB 비밀번호 | (직접 정한 값) |
| `MARIADB_DATABASE` | DB 이름 | `llm_ai_lab` |
| `API_BASE_URL` | Streamlit이 부를 FastAPI 주소 | `http://127.0.0.1:9100` |
| `APP_PUBLIC_URL` | 폰 QR에 넣을 주소 (같은 와이파이의 PC IP) | `http://localhost:8502` |
| `RAG_ENABLED` | `0`이면 RAG 끄기 | `1` |

### 8-4. DB와 사용자 만들기 (처음 한 번)

아래 내용을 `01_setup.sql`로 저장하고, 비밀번호를 `.env`의 `MARIADB_PASSWORD`와 같은 값으로 바꿉니다.

```sql
CREATE DATABASE IF NOT EXISTS llm_ai_lab CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'llm_lab_user'@'localhost' IDENTIFIED BY '여기에_비밀번호';
CREATE USER IF NOT EXISTS 'llm_lab_user'@'127.0.0.1' IDENTIFIED BY '여기에_비밀번호';

GRANT ALL PRIVILEGES ON llm_ai_lab.* TO 'llm_lab_user'@'localhost';
GRANT ALL PRIVILEGES ON llm_ai_lab.* TO 'llm_lab_user'@'127.0.0.1';
FLUSH PRIVILEGES;

-- 벡터 기능 확인: should_be_0 이 0 이면 OK
SELECT VERSION(), VEC_DISTANCE_COSINE(VEC_FromText('[1,0,0]'), VEC_FromText('[1,0,0]')) AS should_be_0;
```

관리자(root)로 실행합니다.

```powershell
cmd /c '"C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p -P 3307 < 01_setup.sql'
```

### 8-5. 테이블 만들기와 데이터 넣기

```powershell
python -m backend.init_db
```

- 테이블 7개를 만들고 `data/companies.json`의 회사와 인재상을 넣습니다.
- 이미 있는 테이블과 회사는 건너뛰므로 여러 번 실행해도 안전합니다.

> **꼬리질문 기능 이전에 만든 DB를 쓰는 경우에만** `02_add_parent_question.sql`을 한 번 실행해 `parent_question_id` 컬럼을 추가하세요. 새로 만든 DB에는 이미 들어 있습니다.
>
> ```powershell
> cmd /c '"C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p -P 3307 < 02_add_parent_question.sql'
> ```

### 8-6. RAG 조각 만들기

```powershell
python -m backend.build_chunks           # 전체 회사
python -m backend.build_chunks 카카오     # 한 회사만
```

OpenAI 임베딩 API를 회사마다 1번 부릅니다. 인재상 데이터를 바꿨다면 다시 실행하세요.
검색이 잘 되는지 확인하려면:

```powershell
python -m backend.rag_search 카카오 "실패를 두려워하지 않는 도전"
```

### 8-7. 서버 켜기 (터미널 2개)

**터미널 1: FastAPI**

```powershell
uvicorn backend.main:app --reload --port 9100
```

`http://127.0.0.1:9100/api/health` 에서 `{"status":"ok",...}` 가 나오면 성공입니다.

**터미널 2: Streamlit**

```powershell
streamlit run interview_streamlit_app.py --server.port 8502
```

브라우저에서 `http://localhost:8502` 가 열립니다. 처음 들어가면 접근 코드가 자동으로 만들어지고 주소창에 `?code=...` 가 붙습니다.

### 8-8. 폰에서 쓰기 (선택)

1. PC와 폰을 **같은 와이파이**에 연결합니다.
2. `.env`의 `APP_PUBLIC_URL`을 `http://PC의IP:8502`로 바꿉니다. (PowerShell에서 `ipconfig`로 IPv4 주소 확인)
3. Streamlit을 `--server.address 0.0.0.0`으로 켜고, 필요하면 Windows 방화벽에서 8502 포트를 허용합니다.
4. 사이드바 **📱 폰에서 열기 (QR)** 를 폰 카메라로 찍습니다.

> 브라우저는 **https 페이지나 localhost에서만** 마이크를 열어 줍니다. 그래서 폰에서 `http://192.168...`로 들어오면 마이크는 쓸 수 없고 텍스트 답변만 됩니다. 폰에서 마이크까지 쓰려면 자체 서명 인증서로 두 서버를 https로 켜야 합니다.

---

## 9. 테스트

```powershell
pytest
```

- **MariaDB와 OpenAI 없이** 돌아갑니다.
  - `TEST_DATABASE_URL` 환경 변수로 DB를 임시 **SQLite** 파일로 바꿉니다.
  - SQLite에는 벡터 함수가 없어서, `VEC_FromText`, `VEC_DISTANCE_COSINE`을 같은 이름의 **파이썬 함수로 등록**해 흉내 냅니다.
  - OpenAI 클라이언트는 미리 정한 JSON을 돌려주는 **가짜 client**를 주입합니다. (`client=None` 주입 방식)
- API 키가 없어도, 돈이 들지 않고, 몇 초 안에 끝납니다.

| 파일 | 확인하는 것 |
|---|---|
| `test_interview.py` | 면접 시작 → 질문 → 답변 → 피드백 전체 흐름, 지어낸 인용문 차단, 근거 없는 strong 강등, 남의 데이터 접근 차단, 접근 코드 해시 저장, 짧은 답변 거부, 사고 과정 판정 정리 |
| `test_rag.py` | 문장 자르기, 여러 번 실행해도 중복 없는 조각 저장(회사당 API 1번), 가까운 조각 먼저 검색, RAG 실패 시 빈 목록, 자료 없을 때 company_fit 비우기 |
| `test_answer_check.py` | 맞춤법 교정 검사 (지어낸 교정 버림), 군말 세기, 말 속도, 말하기 피드백의 지어낸 인용 버림, 마이크 답변에 말하기 피드백 추가 |
| `test_follow_up.py` | 꼬리질문 생성, 피드백에 없는 꼬리질문 거부, 중복 방지, 깊이 제한 |
| `test_regenerate.py` | 다른 질문 받기: 답변 없으면 교체, 있으면 기록을 남기고 새로 추가, 남의 질문 거부 |
| `test_readiness.py` | 준비도 집계: 최근 판정, 목표 항목만 세기, 다음 연습 항목 |
| `test_realtime.py` | 가짜 OpenAI로 받아쓰기 중계 확인, 틀린 접근 코드면 연결 거부 |

---

## 10. 설계에서 신경 쓴 점

### LLM을 믿되, 검사한다

LLM은 그럴듯하게 지어냅니다. 그래서 **LLM이 판단하고, 서버가 검증하는** 구조를 일관되게 썼습니다.

- Structured Outputs(JSON Schema)로 응답 모양을 고정
- 인용문은 원문에 정말 있는지 서버가 확인 (피드백, 맞춤법, 말하기 모두)
- 근거 없는 칭찬(strong)은 자동 강등
- 숫자(군말 횟수, 말 속도, 준비도)는 LLM 대신 서버가 계산
- 고친 글 전체는 LLM이 아니라 서버가 교정 목록으로 직접 조립
- 사용자 답변 안의 지시문은 따르지 않도록 프롬프트에 명시 (프롬프트 인젝션 대비)

### 개인정보를 최소로

- 회원가입, 이메일, 비밀번호 없음
- 접근 코드는 SHA-256 해시만 저장
- OpenAI API 키는 서버에만 있고, 브라우저로는 절대 보내지 않음 (실시간 받아쓰기도 서버 중계)

### 비용 보호

- 답변 1번 = 피드백 LLM 호출 1번 (모든 항목을 한 번에 평가)
- 답변 길이 2000자 제한, 마이크 연결 최대 5분
- 임베딩은 회사마다 묶어서 1번 호출
- 꼬리질문 만들기, 준비도는 LLM 없이 처리

### 기록을 지우지 않는다

- 다시 답하면 `attempt_no`가 늘어날 뿐, 예전 답변과 피드백은 그대로
- 답한 질문을 바꿀 때는 덮어쓰지 않고 새 질문을 추가

---

## 11. 한계

- **인재상 데이터는 수집 시점 기준**입니다. 회사가 채용 페이지를 바꾸면 `companies.json`을 직접 고치고 `build_chunks`를 다시 실행해야 합니다.
- **질문이 실제 그 회사의 면접 질문은 아닙니다.** 공개된 인재상을 근거로 "이런 걸 물을 수 있다"고 만든 연습용 질문입니다.
- **말하기 피드백은 받아쓴 글자만 봅니다.** 목소리 크기, 떨림, 억양, 발음, 표정은 알 수 없습니다. 말 속도에는 생각하느라 멈춘 시간도 들어갑니다.
- 받아쓰기 모델이 군말("음", "어")을 지워 버리는 경우가 있어, 군말 횟수가 실제보다 적게 나올 수 있습니다.
- LLM 평가라서 **같은 답변이라도 판정이 조금씩 달라질 수** 있습니다.
- 접근 코드를 잃으면 기록을 복구할 수 없습니다.
- 폰에서 마이크를 쓰려면 https 설정이 필요합니다.
- 로컬 PC에서 돌리는 개인 프로젝트라 배포, 동시 사용자, 속도 제한(rate limit)은 고려하지 않았습니다.

---

## 12. 앞으로 할 일

- [ ] **오늘의 3문제**: 준비도에서 약한 항목 위주로 매일 3문제 추천
- [ ] 자기소개서를 넣으면 자소서 내용을 파고드는 질문 만들기
- [ ] 같은 질문의 1차 / 2차 / 3차 답변 변화를 그래프로 보기
- [ ] 회사 인재상 데이터를 주기적으로 다시 확인하는 도구
- [ ] 직무별(개발, 영업, 기획...) 질문 모드
- [ ] Docker Compose로 MariaDB + FastAPI + Streamlit 한 번에 실행
- [ ] 클라우드 배포와 API 속도 제한

---

## 참고

- 인재상 원문의 저작권은 각 회사에 있습니다. 이 프로젝트는 학습과 면접 연습 목적으로 출처를 밝혀 사용합니다.
- 이 저장소에는 API 키, 비밀번호 같은 비밀 정보가 들어 있지 않습니다. 직접 실행하려면 `.env`를 만들어 본인 값을 넣으세요.
