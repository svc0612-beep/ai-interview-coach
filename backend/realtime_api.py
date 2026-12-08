"""실시간 받아쓰기: 브라우저 ⇄ (WebSocket) ⇄ FastAPI ⇄ (WebSocket) ⇄ OpenAI Realtime API

왜 FastAPI가 중간에 있나요?
  브라우저가 OpenAI에 직접 붙으면 API 키를 브라우저에 줘야 합니다. (누구나 개발자 도구로 볼 수 있음)
  그래서 브라우저는 우리 서버에만 붙고, 서버가 .env의 키로 OpenAI에 대신 붙습니다. (프록시/중계)

메시지 흐름
  브라우저 → 서버: 마이크 소리 조각 (PCM16, 24kHz, 바이너리)
  서버 → OpenAI:   {"type": "input_audio_buffer.append", "audio": base64}
  OpenAI → 서버:   conversation.item.input_audio_transcription.delta / .completed
  서버 → 브라우저: {"type": "delta" | "done", "item_id": ..., "text": ...}  (필요한 것만 골라서 짧게)
"""
import asyncio
import base64
import json
import os

import websockets
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.access import find_learner_id
from backend.config import require_api_key

router = APIRouter(tags=["realtime"])

OPENAI_WS_URL = "wss://api.openai.com/v1/realtime?intent=transcription"
REALTIME_TRANSCRIBE_MODEL = os.getenv("OPENAI_REALTIME_TRANSCRIBE_MODEL", "gpt-4o-transcribe")
MAX_SECONDS = 5 * 60  # 한 번 연결은 최대 5분 (비용 보호)

# 연결 직후 OpenAI에 보내는 설정
SESSION_UPDATE = {
    "type": "session.update",
    "session": {
        "type": "transcription",
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": 24000},   # 브라우저에서 24kHz PCM16으로 맞춰 보냄
                "transcription": {
                    "model": REALTIME_TRANSCRIBE_MODEL,
                    "language": "ko",
                    # 말하기 피드백을 위해 군말도 지우지 말고 적어 달라고 부탁합니다. (부탁일 뿐, 100% 지켜지진 않음)
                    "prompt": "한국어 취업 면접 답변입니다. 말한 그대로 받아쓰세요. '음', '어', '그' 같은 군말과 반복한 말도 지우지 말고 적으세요.",
                },
                # server_vad: 말이 잠깐 멈추면 OpenAI가 알아서 한 문장(턴)을 끊어 받아씁니다.
                "turn_detection": {"type": "server_vad", "silence_duration_ms": 600},
                "noise_reduction": {"type": "near_field"},       # 노트북/헤드셋 마이크용 잡음 제거
            }
        },
    },
}


@router.websocket("/ws/transcribe")
async def transcribe_ws(browser: WebSocket):
    # 1) 접근 코드 확인. 브라우저 WebSocket은 헤더를 못 붙여서 주소의 ?code= 로 받습니다.
    code = browser.query_params.get("code", "")
    learner_id = await asyncio.to_thread(find_learner_id, code) if code else None  # DB 조회는 동기 함수라 스레드에서
    if learner_id is None:
        await browser.close(code=4401, reason="invalid access code")
        return
    await browser.accept()

    # 2) 서버가 대신 OpenAI에 연결 (API 키는 서버에만 있음)
    try:
        openai_ws = await websockets.connect(
            OPENAI_WS_URL, additional_headers={"Authorization": f"Bearer {require_api_key()}"}
        )
    except Exception:
        await browser.send_json({"type": "error", "text": "OpenAI 실시간 연결에 실패했습니다."})
        await browser.close()
        return

    async with openai_ws:
        await openai_ws.send(json.dumps(SESSION_UPDATE))

        async def browser_to_openai():
            """마이크 소리 조각을 받아 base64로 바꿔 OpenAI에 넘깁니다."""
            while True:
                message = await browser.receive()
                if message["type"] == "websocket.disconnect":
                    return
                if message.get("bytes"):
                    await openai_ws.send(json.dumps({
                        "type": "input_audio_buffer.append",
                        "audio": base64.b64encode(message["bytes"]).decode("ascii"),
                    }))
                elif message.get("text") == "stop":
                    # 녹음 끝: 아직 안 끊긴 마지막 말도 받아쓰게 확정합니다.
                    await openai_ws.send(json.dumps({"type": "input_audio_buffer.commit"}))

        async def openai_to_browser():
            """OpenAI 이벤트 중 받아쓰기 결과만 골라 브라우저에 보냅니다."""
            async for raw in openai_ws:
                event = json.loads(raw)
                kind = event.get("type", "")
                if kind == "conversation.item.input_audio_transcription.delta":
                    await browser.send_json({"type": "delta", "item_id": event["item_id"], "text": event["delta"]})
                elif kind == "conversation.item.input_audio_transcription.completed":
                    await browser.send_json({"type": "done", "item_id": event["item_id"], "text": event["transcript"]})
                elif kind == "error":
                    # 빈 버퍼를 commit 했을 때 나는 오류는 무시 (말없이 정지 버튼을 누른 경우)
                    if "buffer" not in json.dumps(event).lower():
                        await browser.send_json({"type": "error", "text": event.get("error", {}).get("message", "OpenAI 오류")})

        # 3) 두 방향을 동시에 돌리고, 한쪽이 끝나거나 시간이 다 되면 정리
        tasks = [asyncio.create_task(browser_to_openai()), asyncio.create_task(openai_to_browser())]
        try:
            await asyncio.wait(tasks, timeout=MAX_SECONDS, return_when=asyncio.FIRST_COMPLETED)
        except WebSocketDisconnect:
            pass
        finally:
            for t in tasks:
                t.cancel()
    try:
        await browser.close()
    except RuntimeError:
        pass  # 이미 닫힘
