"""공통 설정. API 키/비밀번호는 .env에서만 읽습니다. (V5 config.py를 줄여서 가져옴)"""
import os
from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

# RAG 임베딩: 문장 → 숫자 1536개. 모델을 바꾸면 차원(숫자 개수)이 달라질 수 있어 둘을 함께 둡니다.
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIM = 1536
# RAG를 끄고 싶을 때 .env에 RAG_ENABLED=0 (테스트에서는 실제 OpenAI를 부르지 않도록 끕니다)
RAG_ENABLED = os.getenv("RAG_ENABLED", "1") != "0"

# 답변 길이 제한: 너무 긴 답변은 비용이 커지므로 서버에서 막습니다.
MAX_ANSWER_CHARS = 2000


def require_api_key() -> str:
    key = os.getenv("OPENAI_API_KEY", "")
    if not key or key == "put_your_api_key_here":
        raise RuntimeError("OPENAI_API_KEY가 없습니다. .env를 확인하세요.")
    return key


def mariadb_settings() -> dict:
    return {
        "host": os.getenv("MARIADB_HOST", "127.0.0.1"),
        "port": int(os.getenv("MARIADB_PORT", "3307")),
        "user": os.getenv("MARIADB_USER", "llm_lab_user"),
        "password": os.getenv("MARIADB_PASSWORD", ""),
        "database": os.getenv("MARIADB_DATABASE", "llm_ai_lab"),
    }
