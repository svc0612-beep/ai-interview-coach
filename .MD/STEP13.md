# STEP 13. MariaDB 11.4 → 11.8 바꾸기 (RAG 1단계)

## RAG를 어떤 순서로 하나요?
| 단계 | 할 일 | 상태 |
|---|---|---|
| **13** | MariaDB 11.8 설치 (VECTOR 타입이 생김) | 👉 지금 |
| 14 | 인재상 원문을 조각(chunk)으로 나눠 임베딩하고 VECTOR 컬럼에 저장 | 다음 |
| 15 | 질문 만들 때와 피드백할 때, 비슷한 조각을 찾아 근거로 넣기 | 그다음 |

**왜 11.8인가요?** 지금 쓰는 11.4에는 VECTOR 타입이 없어요. 11.7부터 생겼고, 11.8은 그중 오래 지원하는 LTS 버전이에요. 문장을 숫자 1536개(임베딩)로 바꿔 저장하고, "뜻이 가까운 문장"을 DB가 직접 찾게 하려면 이게 필요해요.

**이번 단계에서 받을 파일:** `step13/01_setup.sql` 1개. 코드는 바뀌지 않아요.


11.8은 VECTOR 타입과 벡터 인덱스를 지원하는 LTS(장기 지원) 버전입니다. V5 수업 코드도 11.8 기준입니다.
지금 DB에는 회사 데이터와 연습 면접 기록만 있어서 **새로 설치하고 처음부터 다시 만드는 방법**이 가장 간단합니다.

> ⚠️ 2번에서 11.4를 지우면 그 안의 데이터가 사라집니다. 다른 프로젝트 데이터가 같은 MariaDB에 있다면 1번 백업을 꼭 하세요.

## 1. (선택) 백업
```powershell
& "C:\Program Files\MariaDB 11.4\bin\mariadb-dump.exe" -u root -p -P 3307 --databases llm_ai_lab > "$HOME\Desktop\llm_ai_lab_backup.sql"
```
면접 코치 데이터만 있다면 건너뛰어도 됩니다. 회사 19곳은 `python -m backend.init_db`로 다시 넣을 수 있으니까요. 지난 면접 기록은 사라집니다.

## 2. 11.4 서비스 멈추고 삭제
1. 실행 중인 uvicorn, streamlit 창은 Ctrl+C로 끄기
2. Windows 검색 → **"프로그램 추가/제거"** → `MariaDB 11.4` → 제거
3. 데이터 폴더가 남아 있으면 지우기 (보통 `C:\Program Files\MariaDB 11.4\data`). 남아 있으면 새 설치와 포트가 꼬일 수 있습니다.

## 3. 11.8 설치
1. https://mariadb.org/download/ → **MariaDB Server 11.8 (LTS)** / Windows / MSI 받기
2. 설치 화면에서
   - root 비밀번호 설정 (잊지 마세요)
   - **TCP port: 3307** (지금 .env와 같게)
   - "Use UTF8 as default server's character set" 체크
   - "Install as service" 체크
3. 설치 끝

## 4. DB와 사용자 만들기
`step13/01_setup.sql`을 `interview_coach` 폴더에 넣고:
```powershell
cd C:\Users\svc06\OneDrive\Desktop\interview_coach
Get-Content .\01_setup.sql | & "C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p -P 3307
```
root 비밀번호를 입력하면 마지막에 이렇게 나와야 합니다.
```text
VERSION()        should_be_0
11.8.x-MariaDB   0
```
`0`이 나오면 VECTOR 기능이 동작하는 것입니다.

## 5. 면접 코치 테이블 다시 만들기
```powershell
.\.venv\Scripts\Activate.ps1
python -m backend.init_db
python -c "from sqlalchemy import text; from backend.db import engine; print(engine.connect().execute(text('SELECT VERSION()')).scalar())"
```
- `초기화 성공: 새 회사 19곳 추가` (예시 회사 5곳은 이제 companies.json에 없으니 안 들어갑니다)
- 두 번째 줄에 `11.8.x-MariaDB`

## 6. 앱 다시 확인
uvicorn, streamlit을 다시 켜고 접속합니다.
- 예전 접근 코드(즐겨찾기 주소)는 DB가 새로 생겨서 **더 이상 안 됩니다.** "새 코드로 시작하기"를 누르고 새 주소를 즐겨찾기하세요.
- 회사 목록에 19곳이 보이고, 면접 1회(질문 → 답변 → 피드백)가 끝까지 되면 업그레이드 완료입니다.

## 오류가 나면
| 증상 | 원인 |
|---|---|
| 설치 중 "port 3307 is in use" | 11.4 서비스가 아직 살아 있음. 작업 관리자 → 서비스 → MariaDB 중지 후 다시 |
| `Access denied for user 'llm_lab_user'` | 4번을 안 했거나, .env 비밀번호가 01_setup.sql의 '1234'와 다름 |
| `FUNCTION VEC_FromText does not exist` | 11.8이 아니라 예전 버전에 접속 중. `SELECT VERSION()` 확인 |
| `mariadb.exe`를 못 찾음 | 설치 경로가 다름. `C:\Program Files\` 아래 MariaDB 폴더 이름 확인 |

## 끝나면 알려 주세요
4번의 `should_be_0` 결과와 5번의 버전 출력(`11.8.x-MariaDB`)을 보내 주시면 14단계(조각 나누기 + 임베딩 저장)를 드릴게요.
