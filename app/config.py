import os
from pathlib import Path
from dotenv import load_dotenv, set_key

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
DATA_DIR = BASE_DIR / "data"

load_dotenv(ENV_PATH, override=True)


class Settings:
    def __init__(self) -> None:
        self.reload()

    def reload(self) -> None:
        load_dotenv(ENV_PATH, override=True)
        self.llm_provider: str = os.getenv("LLM_PROVIDER", "auto").strip().lower()
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
        self.openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
        self.openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        self.ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
        self.ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip()
        self.rag_top_k_hotels: int = int(os.getenv("RAG_TOP_K_HOTELS", "4"))
        self.rag_top_k_knowledge: int = int(os.getenv("RAG_TOP_K_KNOWLEDGE", "3"))
        self.memory_window_turns: int = int(os.getenv("MEMORY_WINDOW_TURNS", "12"))
        db_rel = os.getenv("DATABASE_PATH", "data/chat_memory.db").strip()
        self.database_path: Path = BASE_DIR / db_rel if not os.path.isabs(db_rel) else Path(db_rel)

        # Primary + external + Hugging Face datasets
        self.hotels_csv_path: Path = DATA_DIR / "hotels_vietnam.csv"
        self.faq_json_path: Path = DATA_DIR / "hotel_faq_concierge.json"
        self.travel_guide_json_path: Path = DATA_DIR / "vietnam_travel_guide.json"
        self.hf_dialogues_path: Path = DATA_DIR / "hf_vietnam_dialogues.json"
        self.hf_playbooks_path: Path = DATA_DIR / "hf_hospitality_playbooks.json"
        self.hf_tripadvisor_path: Path = DATA_DIR / "hf_tripadvisor_vn.json"
        self.hf_manifest_path: Path = DATA_DIR / "hf_manifest.json"

    def update_env(self, updates: dict[str, str]) -> None:
        if not ENV_PATH.exists():
            ENV_PATH.write_text("", encoding="utf-8")
        allowed = {
            "LLM_PROVIDER",
            "GEMINI_API_KEY",
            "GEMINI_MODEL",
            "OPENAI_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_MODEL",
            "OLLAMA_BASE_URL",
            "OLLAMA_MODEL",
        }
        for key, value in updates.items():
            if key in allowed and value is not None:
                set_key(str(ENV_PATH), key, str(value).strip())
        self.reload()

    def public_dict(self) -> dict:
        return {
            "llm_provider": self.llm_provider,
            "gemini_configured": bool(self.gemini_api_key),
            "gemini_model": self.gemini_model,
            "openai_configured": bool(self.openai_api_key),
            "openai_base_url": self.openai_base_url,
            "openai_model": self.openai_model,
            "ollama_base_url": self.ollama_base_url,
            "ollama_model": self.ollama_model,
            "rag_top_k_hotels": self.rag_top_k_hotels,
            "memory_window_turns": self.memory_window_turns,
        }


settings = Settings()
