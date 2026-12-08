"""AI 면접 코치 화면. 실행: streamlit run interview_streamlit_app.py --server.port 8502

흐름: 회사 고르기 → 질문 받기 → 텍스트로 답하기 → 항목별 피드백 + 고쳐 쓴 답 → 다시 답하기 / 다음 질문
접근 코드는 주소창의 ?code=... 에 담아 둡니다. 이 주소를 즐겨찾기하면 다음에도 내 기록이 보입니다.
"""
import io
import os

import requests
import streamlit as st
from dotenv import load_dotenv

from realtime_mic import realtime_mic

load_dotenv()
BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:9100").rstrip("/")
PUBLIC_URL = os.getenv("APP_PUBLIC_URL", "http://localhost:8502").rstrip("/")

# STEP 20 https 모드: streamlit을 --server.sslCertFile 로 켰으면 FastAPI도 https로 켠 것으로 봐요.
#   (폰 마이크는 https 페이지에서만 열리고, https 페이지는 ws:// 가 아닌 wss:// 로만 연결할 수 있어서
#    두 서버를 같이 https로 켭니다. 켜는 명령은 STEP20.md)
# 인증서는 직접 만든 '자체 서명'이라, 파이썬(requests)에게 "이 인증서 파일을 믿어"라고 알려 줘요(VERIFY).
SSL_CERT = st.get_option("server.sslCertFile")
HTTPS = bool(SSL_CERT)
if HTTPS:
    BASE = BASE.replace("http://", "https://")
VERIFY = SSL_CERT if HTTPS else True
# 실시간 받아쓰기 WebSocket 주소. 실제로는 브라우저(realtime_mic.py JS)가 '지금 연 페이지 주소'의
# 호스트(localhost 또는 PC의 IP)와 https 여부를 보고 ws:// 또는 wss:// 로 바꿔서 연결해요.
WS_URL = BASE.replace("https://", "wss://").replace("http://", "ws://") + "/ws/transcribe"

VERDICT_LABEL = {"strong": "🟢 충분", "needs_work": "🟡 보완 필요", "missing": "⚪ 안 보임"}

# STEP 20: 화면 전체에서 같은 색 규칙을 씁니다.
#   초록 = 충분 · 주황 = 보완 필요 · 회색 = 안 보임/해당 없음 · 파랑 = 안내·예시 답변
# ":green-badge[글자]" 는 Streamlit 마크다운의 배지 문법이에요. (1.44 이상)
VERDICT_BADGE = {"strong": ":green-badge[충분]", "needs_work": ":orange-badge[보완 필요]",
                 "missing": ":gray-badge[안 보임]"}

st.set_page_config(page_title="AI 면접 코치", page_icon="🎯", layout="wide")

# 화면 폭과 간격 통일. wide 모드는 큰 모니터에서 글줄이 너무 길어져서 최대 폭을 1100px로 묶어요.
# [data-testid=...] 는 Streamlit이 붙여 주는 이름표라서, 비교적 안전하게 고를 수 있어요.
st.markdown("""
<style>
[data-testid="stMainBlockContainer"] {max-width: 1100px; padding-top: 2.5rem;}
button[data-baseweb="tab"] p {font-size: 0.95rem; font-weight: 600;}
/* 폰(좁은 화면): 좌우 여백을 줄이고, 탭이 넘치면 옆으로 밀어서 볼 수 있게 */
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] {padding: 1.5rem 0.75rem 3rem;}
  [data-baseweb="tab-list"] {overflow-x: auto; flex-wrap: nowrap;}
  button[data-baseweb="tab"] {padding-left: 0.4rem; padding-right: 0.4rem;}
  button[data-baseweb="tab"] p {font-size: 0.85rem;}
  h3 {font-size: 1.2rem;}
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------
# API 호출 도우미
# ---------------------------------------------------------------

class ApiError(Exception):
    pass


def call(method: str, path: str, code: str | None = None, **kwargs):
    """FastAPI를 부르고 JSON을 돌려줍니다. 실패하면 ApiError(한국어 메시지)."""
    headers = {"X-Access-Code": code} if code else {}
    try:
        r = requests.request(method, f"{BASE}{path}", headers=headers, timeout=90, verify=VERIFY, **kwargs)
    except requests.RequestException as exc:
        raise ApiError(f"API 서버에 연결하지 못했습니다 ({BASE}). uvicorn이 켜져 있는지 확인하세요.") from exc
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = r.text
        if r.status_code == 422:
            detail = "입력 값을 확인하세요. 답변은 10자 이상 2000자 이하로 써 주세요."
        raise ApiError(f"[{r.status_code}] {detail}")
    return r.json()


def md_escape(text: str) -> str:
    """사용자 글에 있는 마크다운 기호가 화면을 깨뜨리지 않도록 막습니다."""
    for ch in "\\`*_[]#<>|~$:":
        text = text.replace(ch, "\\" + ch)
    return text


def highlight(answer: str, quotes: list[str]) -> str:
    """답변 속 근거 문장에 노란 배경을 칠합니다."""
    shown = md_escape(" ".join(answer.split()))
    for q in sorted({q for q in quotes if q}, key=len, reverse=True):
        shown = shown.replace(md_escape(q), f":orange-background[{md_escape(q)}]")
    return shown


def grid_cells(count: int, per_row: int = 2):
    """카드를 2칸으로 놓을 칸들을 '줄 단위'로 만들어 돌려줍니다. (STEP 20 모바일 대응)
    st.columns(2)를 한 번만 만들고 cols[i % 2]에 번갈아 넣으면, 폰처럼 좁은 화면에서 칸이 세로로 쌓일 때
    1·3·5번이 먼저, 2·4번이 나중에 나와 순서가 뒤섞여요. 줄마다 새 columns를 만들면 순서가 그대로예요."""
    cells = []
    for start in range(0, count, per_row):
        cells.extend(st.columns(per_row)[: min(per_row, count - start)])
    return cells


# ---------------------------------------------------------------
# 접근 코드 (로그인 대신)
# ---------------------------------------------------------------

COOKIE_NAME = "coach_code"   # 브라우저에 접근 코드를 기억해 두는 쿠키 이름


def get_access_code() -> str | None:
    """접근 코드 찾기 순서: ① 주소의 ?code= → ② 브라우저 쿠키 → ③ 둘 다 없으면 새로 만들기."""
    code = st.query_params.get("code")
    if code:
        return code
    # ② localhost:8502만 쳐서 들어와도, 예전에 쓴 코드를 쿠키에서 찾아 주소에 다시 넣어요.
    #    st.context.cookies: 브라우저가 보낸 쿠키를 읽기 전용으로 보여 줘요. (페이지를 처음 열 때 값)
    saved = st.context.cookies.get(COOKIE_NAME)
    if saved and not st.session_state.get("ignore_cookie"):
        st.query_params["code"] = saved
        return saved
    # ③ 첫 방문: 새 코드를 받아 주소창에 넣습니다.
    try:
        code = call("POST", "/api/access/new")["access_code"]
    except ApiError as exc:
        st.error(str(exc))
        return None
    st.query_params["code"] = code
    st.session_state.just_created = True
    return code


def remember_code_in_browser(code: str):
    """쿠키에 코드 저장 (1년). 파이썬은 쿠키를 '쓸' 수 없어서 브라우저 JS로 씁니다.
    코드는 영문, 숫자, -, _ 만 있어서 쿠키에 그대로 넣어도 안전해요."""
    if st.context.cookies.get(COOKIE_NAME) == code or st.session_state.get("cookie_saved") == code:
        return                                   # 이미 저장됨 → 매번 다시 쓰지 않기
    st.html(
        f"<script>document.cookie = '{COOKIE_NAME}={code}; path=/; max-age=31536000; SameSite=Lax';</script>",
        unsafe_allow_javascript=True,
    )
    st.session_state.cookie_saved = code


code = get_access_code()
if code is None:
    st.stop()

try:
    call("GET", "/api/access/me", code)
except ApiError as exc:
    st.error("이 접근 코드로는 기록을 찾을 수 없습니다. 주소가 잘렸거나 다른 서버의 코드일 수 있습니다.")
    if st.button("새 코드로 시작하기"):
        st.session_state.ignore_cookie = True    # 쿠키의 (잘못된) 코드를 다시 쓰지 않게
        st.query_params.clear()
        st.rerun()
    st.stop()

remember_code_in_browser(code)

if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "view" not in st.session_state:
    st.session_state.view = "interview"     # "interview" 또는 "readiness" (STEP 19)


def lan_ip() -> str | None:
    """이 PC의 와이파이(공유기 안) IP 주소, 예: 192.168.0.12.
    UDP 소켓을 바깥 주소로 '연결'만 해 보면 운영체제가 어느 네트워크 카드로 나갈지 정해 주는데,
    그 카드의 IP를 읽는 방법이에요. UDP라서 실제로 아무것도 보내지 않아요."""
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None                       # 인터넷/와이파이에 연결돼 있지 않음
    finally:
        sock.close()


def phone_base_url() -> str | None:
    """폰이 열 주소. 폰에서 localhost는 '폰 자기 자신'이라서 PC의 IP를 써야 해요.
    .env의 APP_PUBLIC_URL이 localhost/127.0.0.1이면 PC의 IP를 자동으로 찾아 씁니다."""
    if "localhost" not in PUBLIC_URL and "127.0.0.1" not in PUBLIC_URL:
        return PUBLIC_URL                 # 직접 적어 둔 주소(IP나 도메인)가 있으면 그대로
    ip = lan_ip()
    if ip is None or ip.startswith("127."):
        return None
    scheme = "https" if HTTPS else "http"
    return f"{scheme}://{ip}:{st.get_option('server.port')}"   # streamlit을 켤 때 쓴 포트 (8502)


# ---------------------------------------------------------------
# 사이드바: 내 기록, 새 면접, 폰에서 열기
# ---------------------------------------------------------------

with st.sidebar:
    st.header("🎯 AI 면접 코치")
    if st.session_state.get("just_created"):
        st.success("접근 코드를 만들었습니다. 지금 주소창의 주소를 **즐겨찾기** 해 두세요. 코드를 잃으면 기록을 되찾을 수 없습니다.")
    else:
        st.caption("주소창의 ?code=... 가 내 열쇠입니다. 즐겨찾기한 주소로 들어오세요.")

    if st.button("➕ 새 면접 시작", width="stretch"):
        st.session_state.session_id = None
        st.session_state.view = "interview"
        st.rerun()
    if st.button("📊 회사별 준비도", width="stretch",
                 type="primary" if st.session_state.view == "readiness" else "secondary"):
        st.session_state.view = "readiness"
        st.rerun()

    st.subheader("내 면접 기록")
    try:
        sessions = call("GET", "/api/interview/sessions", code)["items"]
        if not sessions:
            st.caption("아직 기록이 없습니다.")
        for s in sessions:
            label = f"#{s['session_id']} {s['company_name']} · {(s['created_at'] or '')[:10]}"
            if st.button(label, key=f"open_{s['session_id']}", width="stretch",
                         type="primary" if (s["session_id"] == st.session_state.session_id
                                         and st.session_state.view == "interview") else "secondary"):
                st.session_state.session_id = s["session_id"]
                st.session_state.view = "interview"
                st.rerun()
    except ApiError as exc:
        st.error(str(exc))

    with st.expander("📱 폰에서 열기 (QR)"):
        base = phone_base_url()
        if base is None:
            st.warning("PC의 와이파이 IP를 찾지 못했어요. .env의 APP_PUBLIC_URL에 http://PC의IP:8502 를 직접 적어 주세요.")
        else:
            phone_url = f"{base}/?code={code}"
            try:
                import qrcode
                buffer = io.BytesIO()
                qrcode.make(phone_url).save(buffer, format="PNG")
                st.image(buffer.getvalue(), caption="폰 카메라로 찍으면 같은 기록이 열립니다.")
            except ImportError:
                st.caption("qrcode 패키지가 없습니다: pip install \"qrcode[pil]\"")
            st.caption("QR이 안 찍히면 폰 브라우저에 이 주소를 직접 입력하세요.")
            st.code(phone_url, language=None)
            if HTTPS:
                api_port = BASE.rsplit(":", 1)[-1].split("/")[0]
                api_check = f"https://{base.split('://')[1].split(':')[0]}:{api_port}/api/health"
                st.markdown("**🎤 폰 마이크 준비 (폰마다 처음 한 번)**  \n"
                            "① 위 주소 경고 화면에서 **고급 → 계속(안전하지 않음)**  \n"
                            "② 아래 주소도 폰에서 한 번 열고 똑같이 **계속** → `{\"status\":\"ok\"...}`가 보이면 끝")
                st.code(api_check, language=None)
                st.caption("②는 마이크 소리를 보내는 API 서버(9100)의 인증서를 허용하는 단계예요.")
            else:
                st.caption("🎤 폰에서 마이크를 쓰려면 두 서버를 https로 켜야 해요. (STEP20.md의 https 실행 명령)")
            st.caption("폰과 PC가 **같은 와이파이**여야 해요. 그래도 안 열리면 Windows 방화벽이 8502 포트를 막고 있는 거예요.")
            st.caption("⚠️ 이 QR/주소를 가진 사람은 누구나 내 기록을 볼 수 있습니다. 공유하지 마세요.")


# ---------------------------------------------------------------
# 화면 1: 회사 선택
# ---------------------------------------------------------------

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


def company_screen():
    st.title("어느 회사 면접을 연습할까요?")
    try:
        companies = call("GET", "/api/interview/companies", code)["items"]
    except ApiError as exc:
        st.error(str(exc))
        return
    if not companies:
        st.warning("등록된 회사가 없습니다. python -m backend.init_db 를 먼저 실행하세요.")
        return

    names = {c["id"]: c["name"] + (" (예시)" if c["is_sample"] else "") for c in companies}
    ids = list(names)
    picked = st.session_state.pop("pick_company", None)      # 준비도 화면에서 고른 회사
    company_id = st.selectbox("회사", ids, format_func=lambda i: names[i],
                              index=ids.index(picked) if picked in ids else 0)
    company = call("GET", f"/api/interview/companies/{company_id}", code)

    if company["is_sample"]:
        st.caption("※ 연습용 예시 회사입니다. 실제 회사의 인재상이 아닙니다.")
    st.subheader(f"{company['name']}의 인재상 ({len(company['criteria'])}개)")
    criteria = company["criteria"]
    if criteria:
        st.caption(source_text(criteria[0]["source_url"], criteria[0]["collected_at"]))
    # STEP 20: 한 줄씩 길게 늘어놓지 않고 2칸 카드로 보여 줘요.
    for cell, c in zip(grid_cells(len(criteria)), criteria):
        with cell.container(border=True):
            st.markdown(f"**{c['name']}**")
            st.caption(c["description"])

    if st.button("면접 시작 (항목마다 질문 1개)", type="primary", width="stretch"):
        with st.spinner("인재상에 맞춘 질문을 만드는 중..."):
            try:
                interview = call("POST", "/api/interview/sessions", code, json={"company_id": company_id})
            except ApiError as exc:
                st.error(str(exc))
                return
        st.session_state.session_id = interview["session_id"]
        st.rerun()


# ---------------------------------------------------------------
# 화면 2: 면접 진행 + 피드백
# ---------------------------------------------------------------

THINKING_LABEL = {"reasoning": "판단 근거", "alternatives": "대안 비교", "verification": "검증",
                  "reflection": "회고·적용", "ai_use": "AI·도구 활용"}
THINKING_ICON = {"shown": "🟢", "weak": "🟡", "missing": "⚪", "na": "➖"}


def show_thinking(thinking: dict):
    """🧠 사고 과정 점검: 정답이 아니라 '어떻게 생각했는지'가 드러났는지. ('사고 과정' 탭 안)"""
    st.markdown(" · ".join(
        f"{THINKING_ICON.get(v['verdict'], '⚪')} {THINKING_LABEL[k]}" for k, v in thinking.items() if k in THINKING_LABEL))
    for k, v in thinking.items():
        if k in THINKING_LABEL and v["comment"] and v["verdict"] != "na":
            with st.container(border=True):
                st.markdown(f"{THINKING_ICON.get(v['verdict'], '⚪')} **{THINKING_LABEL[k]}**")
                st.caption(v["comment"])
    st.caption("🟢 드러남 · 🟡 약함 · ⚪ 없음 · ➖ 해당 없음. 요즘 면접은 결과보다 '왜, 무엇과 비교해서, 어떻게 확인했는지'를 봐요.")


def show_company_fit(fb: dict):
    """RAG 결과: 🏢 회사 기준 평가 + 🔎 근거 자료. ('근거 자료' 탭 안)"""
    if "rag_sources" not in fb:
        st.caption("이 답변은 회사 자료 검색(RAG) 기능이 생기기 전에 저장돼서 근거 자료가 없어요.")
        return                                   # STEP 15 이전에 저장된 답변
    sources = fb["rag_sources"]
    st.markdown("**🏢 이 회사 기준으로 보면**")
    if not sources:
        st.caption("답변과 관련된 회사 자료를 찾지 못해서(또는 RAG가 꺼져 있어서) 회사 기준 평가는 건너뛰었어요.")
        return
    if fb.get("company_fit"):
        st.info(fb["company_fit"], icon="🏢")
    else:
        st.caption("회사 자료는 찾았지만, 답변에서 그 자료와 연결할 내용이 없다고 판단했어요.")
    st.markdown(f"**🔎 피드백에 참고한 회사 자료 {len(sources)}개** (RAG 검색 결과)")
    for r in sources:
        with st.container(border=True):
            st.markdown(f"**[자료{r['no']}]** {md_escape(r['content'])}")
            st.caption(f"거리 {r['distance']:.3f} (0에 가까울수록 답변과 관련 깊음) · 출처: {r['source'] or '출처 미기재'}")


MAX_FOLLOW_UP_DEPTH = 3     # 서버(interview_repo.py)와 같은 값


def follow_up_buttons(fb: dict, follow: dict):
    """피드백의 꼬리질문마다 [↳ 이 꼬리질문에 답하기] 버튼. 누르면 그 질문으로 바로 이동합니다."""
    qid = follow["question_id"]
    if follow["depth"] >= MAX_FOLLOW_UP_DEPTH:
        st.caption(f"꼬리질문은 {MAX_FOLLOW_UP_DEPTH}단계까지만 이어갈 수 있어요. 여기까지 버텼다면 충분히 깊게 파고든 거예요.")
        return
    for i, text in enumerate(fb["follow_up_questions"]):
        left, right = st.columns([5, 2])
        left.markdown(f"- {md_escape(text)}")
        existing_id = follow["children"].get(text.strip())
        if existing_id:
            if right.button("이미 만든 꼬리질문 보기", key=f"fu_go_{qid}_{i}"):
                st.session_state[follow["goto_key"]] = existing_id
                st.rerun()
        elif right.button("↳ 이 꼬리질문에 답하기", key=f"fu_new_{qid}_{i}", type="primary"):
            try:
                result = call("POST", f"/api/interview/questions/{qid}/follow-ups", code,
                              json={"question_text": text})
            except ApiError as exc:
                st.error(str(exc))
                return
            st.session_state[follow["goto_key"]] = result["question_id"]   # 다음 화면에서 이 질문을 선택
            st.rerun()


def verdict_summary(criteria: list[dict]):
    """피드백 맨 위 한 줄 요약: 이번 질문의 목표 항목 판정 + 충분/보완/안 보임 개수. (STEP 20)
    처음엔 st.metric 4칸이었는데, 폰에서는 칸이 세로로 4줄 쌓여 화면을 다 차지해서
    배지 한 줄로 바꿨어요. 글자라서 좁으면 자연스럽게 줄바꿈돼요."""
    counts = {k: sum(1 for c in criteria if c["verdict"] == k) for k in VERDICT_BADGE}
    target = next((c for c in criteria if c["is_target"]), None)
    parts = []
    if target:
        parts.append(f"🎯 **{md_escape(target['name'])}** {VERDICT_BADGE.get(target['verdict'], target['verdict'])}")
    parts.append(f"전체 {len(criteria)}개 중 :green-badge[충분 {counts['strong']}] "
                 f":orange-badge[보완 {counts['needs_work']}] :gray-badge[안 보임 {counts['missing']}]")
    st.markdown(" &nbsp;·&nbsp; ".join(parts))


def show_criteria_cards(criteria: list[dict]):
    """인재상 항목별 카드. 목표 항목을 맨 앞에, 2칸으로 나눠 보여 줍니다."""
    ordered = sorted(criteria, key=lambda c: not c["is_target"])     # False(목표)가 먼저
    for cell, c in zip(grid_cells(len(ordered)), ordered):
        with cell.container(border=True):
            target = " · 🎯 목표" if c["is_target"] else ""
            st.markdown(f"{VERDICT_BADGE.get(c['verdict'], c['verdict'])} **{md_escape(c['name'])}**{target}")
            if c["quote"]:
                st.markdown(f"> {md_escape(c['quote'])}")
            if c["advice"]:
                st.caption(c["advice"])


def show_feedback(answer: dict, follow: dict | None = None, is_follow_up: bool = False):
    """한 답변의 피드백. STEP 20부터 '맨 위 요약 → 탭 4개 → 꼬리질문' 순서로 보여 줍니다.
    follow가 있으면(= 지금 질문의 가장 최근 답변) 꼬리질문에 답하기 버튼을 보여 줍니다.
    is_follow_up이 True(= 꼬리질문에 대한 답변)면 답변 구조 점검 줄을 숨깁니다. 꼬리질문 답은 원래 짧으니까요."""
    fb = answer["feedback"]
    criteria = fb["criteria"]

    # ① 맨 위: 판정 요약 + 첫인상 + 딱 하나 고칠 점. 탭을 안 눌러도 핵심이 보이게.
    #    (예전 답변에는 없는 값이 있어서 .get()으로 읽습니다.)
    verdict_summary(criteria)
    if fb.get("first_impression"):
        st.info(f"**면접관의 첫인상** · {fb['first_impression']}", icon="💬")
    if fb.get("next_practice"):
        st.warning(f"**다음 연습에서 딱 하나만 고친다면** → {md_escape(fb['next_practice'])}", icon="👉")

    # ② 자세한 내용은 탭으로 나눕니다. 말하기 피드백은 마이크로 답했을 때만 탭이 생겨요.
    names = ["📋 요약", "✅ 항목별", "🧠 사고", "🔎 근거"]   # 폰 폭에 5개가 들어가게 짧게
    if fb.get("speech"):
        names.append("🎤 말하기")
    # key: 답변이 여러 개라 탭 묶음도 여러 개 → 답변 id로 서로 구분해요.
    tabs = st.tabs(names, key=f"fb_tabs_{answer['answer_id']}")

    with tabs[0]:
        left, right = st.columns(2)
        with left:
            st.markdown("**내 답변** · 근거 문장은 :orange-background[주황색]")
            with st.container(border=True):
                st.markdown(highlight(answer["answer_text"], [c["quote"] for c in criteria]))
        with right:
            st.markdown("**고쳐 쓴 예시 답변**")
            if fb.get("rewritten_answer"):
                st.info(fb["rewritten_answer"])
                st.caption("[대괄호] 부분은 내 실제 경험으로 채우세요. 그대로 외우지 말고 내 말로 다시 답해 보세요.")
            else:
                st.caption("예시 답변이 없어요.")

    with tabs[1]:
        if fb.get("star") and not is_follow_up:
            labels = {"situation": "상황", "task": "내 역할", "action": "행동·이유", "result": "결과·근거"}
            st.markdown("**답변 구조 점검** " + " ".join(
                f"{'✅' if fb['star'].get(k) else '❌'} {v}" for k, v in labels.items()))
        show_criteria_cards(criteria)

    with tabs[2]:
        if fb.get("thinking"):
            show_thinking(fb["thinking"])
        else:
            st.caption("이 답변은 사고 과정 점검 기능이 생기기 전에 저장됐어요.")

    with tabs[3]:
        show_company_fit(fb)

    if fb.get("speech"):
        with tabs[4]:
            show_speech(fb["speech"])

    # ③ 꼬리질문: 다음에 할 행동이라 탭 밖, 맨 아래에 둡니다.
    if fb.get("follow_up_questions"):
        st.markdown("**🗣️ 면접관이 이어서 물을 꼬리질문**")
        if follow:
            follow_up_buttons(fb, follow)
        else:
            for q in fb["follow_up_questions"]:
                st.markdown(f"- {md_escape(q)}")


def show_spelling(result: dict, current_text: str, text_key: str, spell_key: str):
    """맞춤법 검사 결과: 틀린 곳 목록 + [모두 적용] 버튼."""
    with st.container(border=True):
        if not result["corrections"]:
            st.success("맞춤법 오류를 찾지 못했어요.")
            return
        st.markdown(f"**맞춤법 {len(result['corrections'])}곳**")
        for c in result["corrections"]:
            st.markdown(f"- ~~{md_escape(c['wrong'])}~~ → **{md_escape(c['right'])}** · {md_escape(c['reason'])}")
        if current_text != result["checked_text"]:
            st.caption("검사한 뒤에 답변이 바뀌었어요. 다시 검사해 주세요.")
            return

        def apply():
            # 버튼 콜백은 화면을 다시 그리기 "전"에 실행돼서 답변칸 값을 바꿀 수 있습니다.
            st.session_state[text_key] = result["corrected_text"]
            st.session_state.pop(spell_key, None)

        st.button("모두 적용", key=f"apply_{spell_key}", on_click=apply)


def show_speech(speech: dict):
    """마이크 답변의 말하기 피드백."""
    st.markdown("**🎤 말하기 피드백**")
    with st.container(border=True):
        speed = speech.get("speed")
        fillers = speech.get("fillers") or []
        cols = st.columns(2)
        if speed:
            cols[0].metric("말 속도 (1분당 글자)", speed["chars_per_minute"], help="띄어쓰기 제외, 생각한 시간 포함")
            cols[0].caption(f"{speed['label']} · {speed['seconds']}초 동안 {speed['chars']}자")
        total = sum(f["count"] for f in fillers)
        cols[1].metric("군말 횟수", total)
        if fillers:
            cols[1].caption(", ".join(f"'{f['word']}' {f['count']}번" for f in fillers))
        if speech.get("overall"):
            st.markdown(md_escape(speech["overall"]))
        for h in speech.get("habits", []):
            st.markdown(f"> {md_escape(h['quote'])}")
            st.caption(f"{h['problem']} → 이렇게: {h['better']}")
        st.caption("※ 받아쓴 글자만 보고 판단해요. 목소리 크기, 떨림, 억양, 발음은 알 수 없어요. "
                   "받아쓰기가 군말을 일부 지울 수 있어서 실제 군말은 더 많을 수 있어요.")


def show_question_references(company_id: int):
    """질문을 만들 때 RAG로 넣은 회사 참고 자료를 접어서 보여 줍니다. (없으면 아무것도 안 그림)"""
    try:
        refs = call("GET", f"/api/interview/companies/{company_id}/references", code)["items"]
    except ApiError:
        return                       # 근거 표시는 부가 기능이라, 실패해도 면접 화면은 그대로
    if not refs:
        st.caption("이 회사는 인재상 항목 외의 참고글이 없어서, 질문은 인재상 항목만으로 만들었어요.")
        return
    # STEP 20: '질문 더 보기' 접기 안에서 불려요. 접기 안에 접기는 못 넣어서 바로 펼쳐 보여 줍니다.
    st.caption(f"질문을 만들 때 참고한 회사 자료 {len(refs)}개")
    for i, r in enumerate(refs, start=1):
        with st.container(border=True):
            st.markdown(f"**[자료{i}]** {md_escape(r['content'])}")
            st.caption(f"출처: {r['source'] or '출처 미기재 (공식 인재상 아님)'}")


def submit_answer(qid: int, text: str, voice: dict | None):
    """답변 제출. 실패하면 메시지만 보여 주고 화면은 계속 그립니다."""
    if len(text.strip()) < 10:
        st.warning("답변을 10자 이상 써 주세요.")
        return
    payload = {"answer_text": text}
    if voice:
        payload["spoken_text"] = voice["text"]
        payload["speech_seconds"] = voice["seconds"]
    with st.spinner("인재상 항목별로 평가하는 중..." + (" (말하기 피드백 포함)" if voice else "")):
        try:
            call("POST", f"/api/interview/questions/{qid}/answers", code, json=payload)
        except ApiError as exc:
            st.error(str(exc))
            return
    st.session_state[f"clear_{qid}"] = True
    st.rerun()


def regenerate_area(q: dict):
    """🔄 같은 인재상 항목으로 다른 질문 받기. ('질문 더 보기' 안)"""
    help_text = ("같은 인재상 항목으로 다른 질문을 받아요. "
                 + ("이 질문의 답변과 피드백은 '이전 질문' 탭에 남아요." if q["answers"] else "지금 질문은 새 질문으로 바뀌어요."))
    st.caption("질문이 마음에 안 들거나 다른 각도로 연습하고 싶다면")
    if st.button("🔄 이 항목으로 다른 질문 받기", key=f"regen_{q['question_id']}", help=help_text):
        with st.spinner("이전 질문과 겹치지 않는 새 질문을 만드는 중..."):
            try:
                call("POST", f"/api/interview/questions/{q['question_id']}/regenerate", code)
            except ApiError as exc:
                st.error(str(exc))
                return
        st.rerun()


def older_questions(older: list[dict]):
    """🕘 다시 받기 전의 질문들과 그때 쓴 답변 (앞부분만). ('질문 더 보기' 안)"""
    if not older:
        st.caption("아직 다시 받은 질문이 없어요.")
        return
    for old in reversed(older):
        with st.container(border=True):
            st.markdown(f"**{md_escape(old['question_text'])}**")
            for answer in reversed(old["answers"]):
                st.caption(f"{answer['attempt_no']}차 답변: {answer['answer_text'][:80]}…")


def answer_area(q: dict):
    """답변 입력 (마이크, 답변칸, 맞춤법 검사, 제출). 본 질문과 꼬리질문이 같이 씁니다.
    위젯 key에 question_id를 붙여서 질문마다 답변칸이 따로 있어요."""
    qid = q["question_id"]
    text_key = f"answer_text_{qid}"    # 답변칸 글
    voice_key = f"voice_{qid}"         # 마이크 원문과 말한 시간 (말하기 피드백용)
    spell_key = f"spell_{qid}"         # 맞춤법 검사 결과

    # 제출 직후에는 답변칸을 비웁니다. 위젯을 그리기 "전"에만 값을 바꿀 수 있어서 여기서 처리합니다.
    if st.session_state.pop(f"clear_{qid}", False):
        st.session_state[text_key] = ""
        st.session_state.pop(voice_key, None)
        st.session_state.pop(spell_key, None)

    # 실시간 음성 답변: 말하는 동안 글자가 뜨고, [정지]를 누르면 아래 답변칸에 채워짐 (바로 제출하지 않음)
    spoken = realtime_mic(WS_URL, code, key=f"mic_{qid}")
    if spoken and spoken.get("text"):
        st.session_state[text_key] = spoken["text"]
        st.session_state[voice_key] = {"text": spoken["text"], "seconds": spoken.get("seconds") or None}
        st.session_state.pop(spell_key, None)

    # 답변 입력. 맞춤법 검사 버튼이 지금 쓴 글을 읽어야 해서 st.form을 쓰지 않습니다.
    title = ("다시 답하기" if q["answers"] else "답변하기") + (" (꼬리질문)" if q.get("parent_question_id") else "")
    st.text_area(title, key=text_key, height=180, max_chars=2000,
                 placeholder="상황 → 내가 한 행동 → 결과 순서로 써 보세요.")

    if st.session_state.get(voice_key):
        left, right = st.columns([4, 1])
        left.caption("🎤 마이크 답변입니다. 제출하면 말하기 피드백도 함께 받아요. "
                     "(답변칸을 고쳐도 말하기 피드백은 처음 받아쓴 글로 합니다)")
        right.button("텍스트 답변으로 바꾸기", key=f"to_text_{qid}",
                     on_click=lambda: st.session_state.pop(voice_key, None))

    col1, col2 = st.columns(2)
    check = col1.button("✏️ 맞춤법 검사", key=f"spell_btn_{qid}", width="stretch")
    submitted = col2.button("제출하고 피드백 받기", key=f"submit_{qid}", type="primary", width="stretch")
    text = st.session_state.get(text_key, "")

    if check:
        if not text.strip():
            st.warning("검사할 답변을 먼저 써 주세요.")
        else:
            with st.spinner("맞춤법을 확인하는 중..."):
                try:
                    result = call("POST", "/api/interview/spellcheck", code, json={"text": text})
                    result["checked_text"] = text      # 검사한 글을 기억 (검사 뒤에 고쳤는지 확인용)
                    st.session_state[spell_key] = result
                except ApiError as exc:
                    st.error(str(exc))
    if st.session_state.get(spell_key):
        show_spelling(st.session_state[spell_key], text, text_key, spell_key)

    if submitted:
        submit_answer(qid, text, st.session_state.get(voice_key))


def question_chain(root: dict, children: dict[int, list[dict]]) -> list[tuple[dict, int]]:
    """본 질문 아래로 이어진 꼬리질문을 (질문, 깊이) 목록으로. 깊이 우선(DFS)이라 대화 순서대로 나옵니다."""
    result = []

    def walk(item: dict, depth: int):
        result.append((item, depth))
        for child in children.get(item["question_id"], []):
            walk(child, depth + 1)

    walk(root, 0)
    return result


def interview_screen(session_id: int):
    try:
        interview = call("GET", f"/api/interview/sessions/{session_id}", code)
    except ApiError as exc:
        st.error(str(exc))
        st.session_state.session_id = None
        return

    company = interview["company"]
    st.title(f"{company['name']} 모의면접" + (" (예시 회사)" if company["is_sample"] else ""))
    # 질문을 다시 만들면 같은 순번(order_no)에 질문이 여러 개 생길 수 있어요.
    # 순번별로 묶어서, 가장 최근 질문(question_id가 가장 큰 것)을 "지금 질문"으로 보여 줍니다.
    # 꼬리질문(parent_question_id가 있는 것)은 번호 묶음에 넣지 않고, 부모 질문 아래에 따로 모아요.
    groups: dict[int, list[dict]] = {}
    children: dict[int, list[dict]] = {}
    for item in sorted(interview["questions"], key=lambda x: (x["order_no"], x["question_id"])):
        if item.get("parent_question_id"):
            children.setdefault(item["parent_question_id"], []).append(item)
        else:
            groups.setdefault(item["order_no"], []).append(item)
    order_nos = list(groups)

    def label(order_no: int) -> str:
        current = groups[order_no][-1]
        done = "✅" if current["answers"] else "⬜"
        return f"{done} Q{order_no}. {current['criterion']['name']}"

    answered = sum(1 for n in order_nos if groups[n][-1]["answers"])
    st.caption(f"답변한 질문 {answered} / {len(order_nos)}")
    order_no = st.radio("질문", order_nos, format_func=label, horizontal=True, label_visibility="collapsed")
    q = groups[order_no][-1]                 # 지금 질문
    older = groups[order_no][:-1]            # 다시 받기 전의 질문들 (답변 기록이 있는 것만 남아 있음)

    # STEP 20: 질문은 테두리 카드 하나에. 참고 자료·다시 받기·이전 질문은 맨 아래 '질문 더 보기'로 옮겼어요.
    with st.container(border=True):
        st.caption(f"Q{q['order_no']} · 이 질문이 보는 인재상")
        st.markdown(f":blue-badge[{md_escape(q['criterion']['name'])}] {md_escape(q['criterion']['description'])}")
        st.subheader(q["question_text"])

    # 꼬리질문이 있으면 "어느 질문에 답할지" 고르기
    chain = question_chain(q, children)
    by_id = {item["question_id"]: (item, depth) for item, depth in chain}
    target_key = f"target_{q['question_id']}"
    goto_key = f"goto_{q['question_id']}"
    # 꼬리질문 버튼을 누른 직후: 라디오를 그리기 "전"에만 값을 바꿀 수 있어서 여기서 옮겨 담아요.
    if st.session_state.get(goto_key) in by_id:
        st.session_state[target_key] = st.session_state.pop(goto_key)
    if st.session_state.get(target_key) not in by_id:
        st.session_state[target_key] = q["question_id"]

    if len(chain) > 1:
        # 라벨에 ✅/⬜를 넣지 않아요. 답변 후 라벨 글자가 바뀌면 Streamlit이 선택 표시를 잃어버려서요.
        def chain_label(question_id: int) -> str:
            item, depth = by_id[question_id]
            if depth == 0:
                return "본 질문"
            short = item["question_text"][:25] + ("…" if len(item["question_text"]) > 25 else "")
            return f"{'↳' * depth} 꼬리{depth}: {short}"
        st.radio("답할 질문", list(by_id), key=target_key, format_func=chain_label, horizontal=True)

    target, depth = by_id[st.session_state[target_key]]
    if depth > 0:
        parent = by_id[target["parent_question_id"]][0]
        last = parent["answers"][-1]["answer_text"] if parent["answers"] else ""
        with st.container(border=True):
            st.markdown(f"**{'↳' * depth} 꼬리질문 {depth}단계:** {md_escape(target['question_text'])}")
            st.caption(f"바로 앞 답변: {last[:120]}{'…' if len(last) > 120 else ''}")
            st.caption("앞 답변을 반복하지 말고, 새 사실(숫자, 이유, 비교, 확인 방법)을 더해 답하세요. "
                       "앞 답변과 말이 다르면 면접관이 짚어요.")

    # 지난 답변들 (최신이 위). 가장 최근 답변에만 꼬리질문 버튼을 붙여요.
    follow = {
        "question_id": target["question_id"], "depth": depth, "goto_key": goto_key,
        "children": {c["question_text"].strip(): c["question_id"] for c in children.get(target["question_id"], [])},
    }
    is_follow_up = bool(target.get("parent_question_id"))
    # STEP 20: 가장 최근 피드백만 펼쳐서 크게 보여 주고, 그 전 답변들은 한 접기 안에 모아요.
    if target["answers"]:
        latest = target["answers"][-1]
        st.markdown(f"#### 📝 {latest['attempt_no']}차 답변 피드백")
        with st.container(border=True):
            show_feedback(latest, follow, is_follow_up=is_follow_up)
        previous = target["answers"][:-1]
        if previous:
            with st.expander(f"🕘 지난 답변 피드백 {len(previous)}개"):
                for answer in reversed(previous):
                    st.markdown(f"**{answer['attempt_no']}차 답변**")
                    show_feedback(answer, None, is_follow_up=is_follow_up)
                    st.divider()

    with st.container(border=True):
        answer_area(target)

    # 화면 맨 아래: 자주 안 쓰는 기능은 접어 둡니다. (접기 안에 접기는 안 돼서 탭으로 나눠요)
    more_label = "🔧 질문 더 보기 · 다른 질문 받기 · 참고 자료" + (f" · 이전 질문 {len(older)}개" if older else "")
    with st.expander(more_label):
        regen_tab, ref_tab, old_tab = st.tabs(["🔄 다른 질문", "🔎 참고 자료", "🕘 이전 질문"],
                                              key=f"more_tabs_{q['question_id']}")
        with regen_tab:
            if depth == 0:
                regenerate_area(q)
            else:
                st.caption("다른 질문 받기는 '본 질문'을 골랐을 때 쓸 수 있어요.")
        with ref_tab:
            show_question_references(company["id"])
        with old_tab:
            older_questions(older)


READINESS_TEXT = {"strong": "충분", "needs_work": "보완 필요", "missing": "안 보임", None: "아직 안 해 봄"}


def readiness_screen():
    """📊 회사별 준비도: 인재상 항목 중 몇 개가 '충분'인지, 다음에 뭘 연습할지."""
    st.title("📊 회사별 준비도")
    st.caption("항목마다 그 항목을 노린 질문(꼬리질문 포함)의 가장 최근 답변 판정으로 셉니다. "
               "예전에 충분이었어도 최근 답이 약하면 최근 판정을 따라요.")
    try:
        items = call("GET", "/api/interview/readiness", code)["items"]
    except ApiError as exc:
        st.error(str(exc))
        return
    if not items:
        st.info("아직 답변한 면접이 없어요. 면접을 하나 해 보면 여기에 준비도가 나와요.")
        return

    for company in items:
        with st.container(border=True):
            left, right = st.columns([3, 1])
            left.subheader(f"{company['company_name']}  {company['strong_count']} / {company['total']}")
            right.caption(f"답변 {company['answer_count']}개 · 마지막 연습 {(company['last_at'] or '')[:10]}")
            st.progress(company["strong_count"] / company["total"] if company["total"] else 0.0)
            # STEP 20: 피드백 화면과 같은 색 배지 (초록 충분 · 주황 보완 · 회색 안 보임/아직)
            for cell, c in zip(grid_cells(len(company["criteria"])), company["criteria"]):
                when = f" · {c['last_at'][:10]}" if c["last_at"] else ""
                badge = VERDICT_BADGE.get(c["verdict"], f":gray-badge[{READINESS_TEXT[c['verdict']]}]")
                cell.markdown(f"{badge} **{md_escape(c['name'])}**{when}")
            if company["next_to_practice"]:
                st.warning(f"다음 연습 추천: **{md_escape(company['next_to_practice'])}**", icon="👉")
            else:
                st.success("모든 항목이 충분이에요. 다른 각도의 질문(🔄)이나 꼬리질문으로 더 다져 보세요.")
            if st.button("이 회사로 새 면접 시작", key=f"ready_go_{company['company_id']}"):
                st.session_state.pick_company = company["company_id"]
                st.session_state.session_id = None
                st.session_state.view = "interview"
                st.rerun()


if st.session_state.view == "readiness":
    readiness_screen()
elif st.session_state.session_id is None:
    company_screen()
else:
    interview_screen(st.session_state.session_id)
