"""실시간 받아쓰기 마이크 (Streamlit 커스텀 컴포넌트 v2).

Streamlit만으로는 "말하는 동안 글자 보여 주기"를 못 해서, 브라우저에서 도는 작은 JavaScript를 붙입니다.
Python 쪽 사용법은 한 줄입니다:

    spoken = realtime_mic(ws_url, access_code, key="mic_1")
    # [정지]를 누른 직후 한 번만 {"text": 받아쓴 전체 글자, "seconds": 말한 시간(초)} 이 들어오고, 평소에는 None

JavaScript가 하는 일 (아래 JS 문자열, 위에서부터 순서대로)
  ① [말하기 시작] → 마이크 권한 요청 (getUserMedia)
  ② 소리를 24kHz로 받아 PCM16(16비트 정수)으로 바꿔 약 0.1초마다 FastAPI WebSocket으로 보냄 (AudioWorklet)
  ③ FastAPI가 OpenAI에서 받아 온 delta(조각) / done(문장 확정)을 화면에 이어 붙임
  ④ [정지] → "stop" 전송 → 마지막 문장이 확정될 때까지 잠깐 기다림 → 전체 글자와 말한 시간을 Python으로 보냄 (setTriggerValue)
"""
import streamlit as st

HTML = """
<div class="mic">
  <button class="start">🎤 말하기 시작</button>
  <button class="stop" disabled>⏹ 정지하고 답변칸에 넣기</button>
  <span class="status">마이크 버튼을 누르고 말해 보세요.</span>
  <div class="live"></div>
</div>
"""

CSS = """
.mic { border: 1px solid var(--st-border-color, #ddd); border-radius: 8px; padding: 12px; }
button { margin: 0 6px 6px 0; padding: 6px 12px; border-radius: 6px; cursor: pointer;
         border: 1px solid var(--st-border-color, #ccc); background: var(--st-secondary-background-color); color: var(--st-text-color); }
button:disabled { opacity: .4; cursor: default; }
.status { font-size: 13px; opacity: .7; }
.live { margin-top: 10px; min-height: 48px; line-height: 1.6; white-space: pre-wrap; color: var(--st-text-color); }
.live .pending { opacity: .55; }   /* 아직 확정 안 된 조각은 흐리게 */
/* STEP 20 폰 대응: 좁은 화면에서는 버튼을 한 줄씩 꽉 차게, 안내 글은 버튼 아래 줄로 */
@media (max-width: 640px) {
  button { display: block; width: 100%; margin: 0 0 6px 0; padding: 10px 12px; }
  .status { display: block; }
}
"""

# AudioWorklet: 오디오 전용 스레드에서 돌며 마이크 소리(Float32, -1~1)를 Int16으로 바꿉니다.
WORKLET = r"""
class PcmWriter extends AudioWorkletProcessor {
  constructor() { super(); this.buf = []; }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        const s = Math.max(-1, Math.min(1, ch[i]));
        this.buf.push(s < 0 ? s * 0x8000 : s * 0x7fff);
      }
      if (this.buf.length >= 2400) {          // 2400개 = 24kHz에서 0.1초
        this.port.postMessage(new Int16Array(this.buf).buffer);
        this.buf = [];
      }
    }
    return true;
  }
}
registerProcessor('pcm-writer', PcmWriter);
"""

JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const $ = (sel) => parentElement.querySelector(sel);
  const startBtn = $('.start'), stopBtn = $('.stop'), status = $('.status'), live = $('.live');

  let ws = null, ctx = null, stream = null;
  let startedAt = 0;     // 듣기 시작한 시각 (말 속도 계산용)
  const order = [];      // 문장(item_id) 순서
  const texts = {};      // item_id → 지금까지 받은 글자
  const finished = {};   // item_id → 확정 여부

  function render() {
    live.innerHTML = '';
    for (const id of order) {
      const span = document.createElement('span');
      span.textContent = texts[id] + ' ';            // textContent: 글자를 HTML로 해석하지 않음 (안전)
      if (!finished[id]) span.className = 'pending';
      live.appendChild(span);
    }
  }
  const fullText = () => order.map((id) => texts[id].trim()).filter(Boolean).join(' ');

  async function start() {
    startBtn.disabled = true;
    order.length = 0; for (const k in texts) delete texts[k]; render();
    // ⓪ 브라우저가 마이크를 막는 경우: http 페이지(PC의 localhost는 예외)에서는 mediaDevices 자체가 없어요.
    if (!window.isSecureContext || !navigator.mediaDevices) {
      status.textContent = '⚠️ 이 주소(http)에서는 브라우저가 마이크를 막아요. 폰에서는 https:// 로 시작하는 주소로 열어 주세요. '
        + '(두 서버를 https로 켜는 방법은 STEP20.md, 폰 준비는 사이드바 📱 QR 안내) 지금은 아래 답변칸에 글로 답할 수 있어요.';
      startBtn.disabled = false;
      return;
    }
    try {
      // ① 마이크
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true } });
      // ② 24kHz 오디오 처리 + Worklet 로드 (코드를 Blob URL로 만들어 파일 없이 로드)
      ctx = new AudioContext({ sampleRate: 24000 });
      const url = URL.createObjectURL(new Blob([data.worklet], { type: 'application/javascript' }));
      await ctx.audioWorklet.addModule(url);
      const node = new AudioWorkletNode(ctx, 'pcm-writer');
      ctx.createMediaStreamSource(stream).connect(node);

      // FastAPI WebSocket 연결 (접근 코드는 주소에)
      // 주소는 '지금 연 페이지'를 따라가요: PC면 localhost, 폰이면 PC의 IP. https 페이지면 wss(암호화).
      const api = new URL(data.ws_url);
      const wsProto = location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsBase = `${wsProto}//${location.hostname}:${api.port}${api.pathname}`;
      ws = new WebSocket(wsBase + '?code=' + encodeURIComponent(data.code));
      ws.binaryType = 'arraybuffer';
      ws.onopen = () => {
        status.textContent = '🔴 듣는 중... 말을 잠깐 멈추면 문장이 확정됩니다.';
        stopBtn.disabled = false;
        startedAt = Date.now();
        node.port.onmessage = (e) => { if (ws.readyState === 1) ws.send(e.data); };
      };
      // ③ 받아쓰기 결과 표시
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg.type === 'error') { status.textContent = '⚠️ ' + msg.text; return; }
        if (!(msg.item_id in texts)) { order.push(msg.item_id); texts[msg.item_id] = ''; }
        if (msg.type === 'delta') texts[msg.item_id] += msg.text;
        if (msg.type === 'done') { texts[msg.item_id] = msg.text; finished[msg.item_id] = true; }
        render();
      };
      ws.onclose = (e) => {
        if (e.code === 4401) status.textContent = '⚠️ 접근 코드가 올바르지 않습니다.';
        cleanupAudio();
        startBtn.disabled = false; stopBtn.disabled = true;
      };
      ws.onerror = () => {
        status.textContent = location.protocol === 'https:'
          ? `⚠️ API 서버(${location.hostname}:${api.port})에 연결하지 못했어요. uvicorn을 https로 켰는지 확인하고, `
            + `이 기기에서 https://${location.hostname}:${api.port}/api/health 를 한 번 열어 '계속'을 눌러 인증서를 허용해 주세요.`
          : '⚠️ API 서버(uvicorn)에 연결하지 못했습니다.';
      };
    } catch (err) {
      // NotAllowedError = 사용자가(또는 브라우저 설정이) 마이크 권한을 거절함
      status.textContent = err.name === 'NotAllowedError'
        ? '⚠️ 마이크 권한이 거절됐어요. 주소창 왼쪽 자물쇠(ⓘ) → 권한에서 마이크를 허용한 뒤 새로고침하세요.'
        : '⚠️ 마이크를 쓸 수 없어요: ' + err.message;
      cleanupAudio();
      startBtn.disabled = false;
    }
  }

  // ④ 정지: 마이크를 먼저 끄고, 마지막 문장이 확정될 시간을 잠깐 준 뒤 Python으로 보냄
  async function stop() {
    stopBtn.disabled = true;
    status.textContent = '마지막 문장 정리 중...';
    const seconds = startedAt ? (Date.now() - startedAt) / 1000 : 0;   // 정리 대기 시간은 빼고 계산
    cleanupAudio();
    if (ws && ws.readyState === 1) ws.send('stop');
    await new Promise((r) => setTimeout(r, 1500));
    if (ws) ws.close();
    const text = fullText();
    status.textContent = text ? '✅ 답변칸에 넣었습니다. 확인하고 고친 뒤 제출하세요.' : '들린 말이 없습니다.';
    if (text) setTriggerValue('spoken', { text: text, seconds: seconds });
  }

  function cleanupAudio() {
    if (stream) { stream.getTracks().forEach((t) => t.stop()); stream = null; }
    if (ctx) { ctx.close(); ctx = null; }
  }

  startBtn.onclick = start;
  stopBtn.onclick = stop;

  // 화면에서 사라질 때(다른 질문 선택 등) 마이크와 연결 정리
  return () => { cleanupAudio(); if (ws) ws.close(); };
}
"""

_mic = st.components.v2.component("interview_realtime_mic", html=HTML, css=CSS, js=JS)


def realtime_mic(ws_url: str, access_code: str, key: str) -> dict | None:
    """[정지]를 누른 직후의 실행에서만 {"text", "seconds"}를 돌려주고, 나머지는 None."""
    result = _mic(
        data={"ws_url": ws_url, "code": access_code, "worklet": WORKLET},
        key=key,
        on_spoken_change=lambda: None,   # 트리거 값을 받으려면 콜백을 하나 등록해야 함
    )
    return result.spoken if result is not None else None
