# 7-b단계: 실시간 음성 답변 (OpenAI Realtime API)

7단계 ⑥~⑨를 먼저 끝낸 뒤에 하세요. 면접 화면에 마이크 상자를 하나 추가합니다.

## 무엇이 되나요
```text
[🎤 말하기 시작] → 말하는 동안 글자가 실시간으로 뜸 (확정 전 조각은 흐리게)
                 → 말을 잠깐 멈추면 그 문장이 확정됨
[⏹ 정지하고 답변칸에 넣기] → 전체 글자가 아래 답변칸에 들어감
                 → 확인하고 고친 뒤 [제출하고 피드백 받기] (기존 흐름 그대로)
```
받아쓴 글자를 바로 제출하지 않는 이유: 음성 인식은 고유명사, 숫자를 가끔 틀립니다. 틀린 글자로 피드백을 받으면 의미가 없으니 한 번 확인하게 했습니다.
소리와 받아쓴 글자는 DB에 저장하지 않습니다. 제출한 답변만 지금처럼 저장됩니다.

## 구조: 왜 FastAPI가 가운데 있나요
```text
브라우저 (JavaScript)          FastAPI (Python)                 OpenAI Realtime API
  마이크 → PCM16 소리 ──WS──▶  /ws/transcribe  ──WS──▶  wss://api.openai.com/v1/realtime
  화면에 글자 표시 ◀──WS──     (API 키는 여기만) ◀──WS──   받아쓰기 이벤트
```
- **WS = WebSocket**: 한 번 연결해 두고 양쪽이 계속 주고받는 통신. HTTP처럼 "요청 1번 → 응답 1번"이 아니라서 실시간에 씁니다.
- 브라우저가 OpenAI에 직접 붙으려면 API 키를 브라우저에 줘야 합니다. 브라우저 코드는 누구나 개발자 도구(F12)로 볼 수 있으니 안 됩니다. 그래서 **서버가 중계**합니다. 이번 단계에서 백엔드 공부가 되는 부분이 여기입니다.

## 넣을 파일
```text
interview_coach/
├─ backend/
│  ├─ realtime_api.py         ← 새 파일: WebSocket 중계 (Python, 백엔드)
│  └─ main.py                 ← 교체: realtime 라우터 연결 2줄 추가
├─ realtime_mic.py            ← 새 파일: 마이크 컴포넌트 (JavaScript가 들어 있는 Python 파일)
├─ interview_streamlit_app.py ← 교체: 마이크 상자 추가
└─ requirements.txt           ← 교체: streamlit 1.51 이상, websockets 추가
```
`.env`에 한 줄 추가 (없어도 기본값 사용)
```text
OPENAI_REALTIME_TRANSCRIBE_MODEL=gpt-4o-transcribe
```

## 1) 백엔드: realtime_api.py (위에서부터 읽기)
| 부분 | 설명 |
|---|---|
| `SESSION_UPDATE` | 연결 직후 OpenAI에 보내는 설정. 24kHz PCM 소리, 한국어, `server_vad`(말이 0.6초 멈추면 문장을 끊어서 받아씀), 잡음 제거 |
| `@router.websocket("/ws/transcribe")` | `@router.get`처럼 WebSocket 주소를 만듭니다. 함수가 `async def`인 점이 지금까지와 다릅니다 |
| 접근 코드 확인 | 브라우저 WebSocket은 헤더를 못 붙여서 `?code=`로 받습니다. 틀리면 4401 코드로 닫고, **OpenAI에는 연결조차 안 합니다** (비용 0) |
| `asyncio.to_thread(find_learner_id, code)` | 3단계의 DB 함수는 동기 함수입니다. async 함수 안에서 그냥 부르면 그동안 서버 전체가 멈추니 별도 스레드에서 돌립니다 |
| `websockets.connect(..., additional_headers={"Authorization": ...})` | 서버가 .env의 키로 OpenAI에 연결 |
| `browser_to_openai()` | 브라우저에서 온 소리(바이트)를 base64 글자로 바꿔 `input_audio_buffer.append`로 보냄. `"stop"`이 오면 `input_audio_buffer.commit`으로 마지막 말 확정 |
| `openai_to_browser()` | OpenAI 이벤트가 많이 오지만, 받아쓰기 `delta`(조각)와 `completed`(확정)만 골라 짧은 JSON으로 바꿔 보냄 |
| `asyncio.wait(tasks, timeout=MAX_SECONDS, ...)` | 두 방향을 **동시에** 돌립니다. 한쪽이 끝나거나 5분이 지나면 둘 다 정리 (비용 보호) |

## 2) 화면: realtime_mic.py
Streamlit 기본 기능으로는 "말하는 동안 글자 보여 주기"가 안 돼서, `st.components.v2.component`로 작은 JavaScript를 붙였습니다. npm 같은 빌드 도구 없이 Python 파일 안에 HTML, CSS, JS를 문자열로 넣는 방식입니다.

JavaScript를 처음 보신다면 이 순서로 읽으세요. 파일 맨 위 주석의 ①~④와 같습니다.
1. **`start()` ①**: `navigator.mediaDevices.getUserMedia(...)` → 브라우저가 마이크 권한을 묻습니다.
2. **`start()` ②**: `new AudioContext({ sampleRate: 24000 })` → 소리를 OpenAI가 원하는 24kHz로 받습니다. `WORKLET`(파일 위쪽)은 소리 숫자(-1~1 소수)를 16비트 정수로 바꿔 0.1초마다 묶어 보냅니다.
3. **`ws.onmessage` ③**: 서버에서 `delta`가 오면 글자를 이어 붙이고, `done`이 오면 그 문장을 확정본으로 바꿉니다. 문장마다 `item_id`가 달라서 순서대로 모읍니다.
4. **`stop()` ④**: 마이크를 끄고 `"stop"`을 보낸 뒤 1.5초 기다렸다가(마지막 문장 확정 대기) `setTriggerValue('text', 전체글자)`로 Python에 넘깁니다.
5. 맨 아래 `return () => {...}`: 다른 질문으로 넘어가 상자가 사라질 때 마이크를 끕니다. (마이크가 켜진 채 남지 않게)

Python 쪽은 `realtime_mic(WS_URL, code, key=...)` 한 줄입니다. [정지]를 누른 직후 한 번만 글자가 오고 평소엔 `None`입니다.
`interview_streamlit_app.py`에서는 그 글자를 `st.session_state[text_key]`에 넣어서 아래 답변칸(`key=text_key`)이 그 글자로 채워지게 합니다.

## 직접 해 볼 것
1. 패키지
   ```powershell
   cd C:\Users\svc06\OneDrive\Desktop\interview_coach
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python -c "import streamlit as st; print(st.__version__, hasattr(st.components, 'v2'))"
   ```
   `1.51` 이상, `True`가 나와야 합니다.
2. 창 1(uvicorn): Ctrl+C로 끄고 다시 `uvicorn backend.main:app --reload --port 9100`
3. 창 2(streamlit): Ctrl+C로 끄고 다시 `streamlit run interview_streamlit_app.py --server.port 8502`
4. 즐겨찾기한 주소(**http://localhost:8502/?code=...**)로 접속 → 면접 열기 → 질문 선택
5. 질문 아래 **🎤 말하기 시작** → 브라우저 마이크 권한 **허용**
6. "🔴 듣는 중..." 이 뜨면 20~30초 답변을 말하기. 말하는 동안 글자가 흐리게 뜨고, 잠깐 쉬면 진하게 확정되는지 보세요.
7. **⏹ 정지하고 답변칸에 넣기** → 아래 답변칸에 글자가 들어옴
8. 잘못 들린 부분을 고치고 **[제출하고 피드백 받기]**

## 확인 (끝났다는 기준)
| 해 보기 | 기대 |
|---|---|
| 말하는 동안 | 1~2초 안에 글자가 뜨기 시작함 |
| 정지 | 답변칸에 전체 글자가 들어감 |
| 고쳐서 제출 | 고친 글자로 피드백 |
| 말하는 도중 다른 질문(Q2) 클릭 | 마이크가 꺼짐 (브라우저 탭의 빨간 마이크 표시가 사라짐) |

## 오류가 나면
| 증상 | 원인 |
|---|---|
| `AttributeError: ... components ... v2` | streamlit이 1.51 미만 → `python -m pip install -U streamlit` |
| ⚠️ 마이크를 쓸 수 없습니다 | 마이크 권한 거부 (주소창 왼쪽 아이콘 → 마이크 허용). `localhost`가 아닌 IP 주소(http://192.168...)로 접속하면 브라우저가 마이크를 막습니다 |
| ⚠️ API 서버(uvicorn)에 연결하지 못했습니다 | 창 1이 꺼져 있음. 또는 main.py 교체를 안 해서 /ws/transcribe가 없음 |
| ⚠️ OpenAI 실시간 연결에 실패했습니다 | .env의 API 키, 또는 Realtime API 사용 권한/한도 |
| 듣는 중인데 글자가 안 뜸 | uvicorn 창에 오류가 있는지 보고 전체를 복사해 알려 주세요. OpenAI가 보낸 `error` 메시지는 마이크 상자에 ⚠️로 뜹니다 |

## 솔직하게 알려 드릴 것
- 백엔드 중계는 **가짜 OpenAI 서버로 자동 테스트**해서 통과했습니다(소리 → 조각/확정 전달, 틀린 코드면 OpenAI에 연결 안 함). 이 테스트는 8단계에서 드립니다.
- 하지만 **실제 OpenAI Realtime API와 실제 브라우저 마이크로는 아직 아무도 돌려 보지 않았습니다.** OpenAI 문서에서 브라우저 받아쓰기 부분이 자주 바뀌어서, 설정 이름 하나가 다를 수 있습니다. 6번에서 글자가 안 뜨면 마이크 상자의 ⚠️ 문구와 uvicorn 창 내용을 그대로 붙여 주세요. 바로 고쳐 드릴게요.
- 폰에서 QR로 열면 http + IP 주소라 브라우저가 마이크를 막습니다. 폰 음성 답변은 나중에 https로 배포할 때 됩니다.
- 비용: 받아쓰기는 말한 시간만큼 과금됩니다. 한 번 연결은 최대 5분으로 막아 두었습니다.
