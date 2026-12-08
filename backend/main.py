"""면접 코치 FastAPI 서버. 실행: uvicorn backend.main:app --reload --port 9100

API 8개 = /api/access/* 2개 + /api/interview/* 6개
+ 실시간 받아쓰기 WebSocket 1개 (/ws/transcribe)
"""
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from openai import APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError, RateLimitError
from sqlalchemy.exc import SQLAlchemyError

from backend.access import router as access_router
from backend.interview_api import router as interview_router
from backend.realtime_api import router as realtime_router
from backend.interview_repo import NotFound

logger = logging.getLogger(__name__)
app = FastAPI(title="AI 면접 코치", version="0.1.0")
app.include_router(access_router)
app.include_router(interview_router)
app.include_router(realtime_router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "interview-coach"}


# ---------- 오류를 한 곳에서 HTTP 응답으로 바꿉니다 ----------

@app.exception_handler(NotFound)
def not_found(request: Request, exc: NotFound):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(SQLAlchemyError)
def db_error(request: Request, exc: SQLAlchemyError):
    logger.error("DB 오류: %s", exc, exc_info=exc)   # exc_info=exc: 진짜 오류 내용을 찍음
    return JSONResponse(status_code=503, content={"detail": "DB 처리 실패: MariaDB와 .env 설정을 확인하세요."})


@app.exception_handler(AuthenticationError)
@app.exception_handler(RateLimitError)
def llm_auth_error(request: Request, exc: Exception):
    logger.error("LLM 인증/한도 오류: %s", exc, exc_info=exc)   # exc_info=exc: 진짜 오류 내용을 찍음
    return JSONResponse(status_code=502, content={"detail": "OpenAI API 키 또는 사용 한도를 확인하세요."})


@app.exception_handler(APIConnectionError)
@app.exception_handler(APITimeoutError)
@app.exception_handler(APIStatusError)
def llm_error(request: Request, exc: Exception):
    logger.error("LLM 통신 오류: %s", exc, exc_info=exc)   # exc_info=exc: 진짜 오류 내용을 찍음
    return JSONResponse(status_code=502, content={"detail": "OpenAI 서비스 통신에 실패했습니다. 잠시 후 다시 시도하세요."})


@app.exception_handler(RuntimeError)
def runtime_error(request: Request, exc: RuntimeError):
    logger.error("서비스 처리 오류: %s", exc, exc_info=exc)   # exc_info=exc: 진짜 오류 내용을 찍음
    return JSONResponse(status_code=503, content={"detail": str(exc)})
