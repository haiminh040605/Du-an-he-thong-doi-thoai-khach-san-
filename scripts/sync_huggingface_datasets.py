"""Sync real hospitality & Vietnam travel datasets from Hugging Face into data/."""
import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
HF_ROWS_URL = "https://datasets-server.huggingface.co/rows"


def fetch_hf_rows(dataset: str, offset: int, length: int = 100, split: str = "train") -> list[dict[str, Any]]:
    resp = httpx.get(
        HF_ROWS_URL,
        params={
            "dataset": dataset,
            "config": "default",
            "split": split,
            "offset": offset,
            "length": length,
        },
        timeout=35.0,
    )
    resp.raise_for_status()
    return [r["row"] for r in resp.json().get("rows", [])]


def _parse_5cd_turns(questions_raw: str) -> list[dict[str, str]]:
    if not isinstance(questions_raw, str) or not questions_raw.strip():
        return []
    # Extract turns using regex robustly because some rows have slightly loose JSON formatting
    turns = []
    pattern = re.compile(
        r'"người dùng"\s*:\s*"([^"]{8,400})"\s*,\s*"chatbot"\s*:\s*"([^"]{15,900})"(?:\s*,\s*"cảm xúc"\s*:\s*"([^"]{1,60})")?',
        flags=re.DOTALL,
    )
    for m in pattern.finditer(questions_raw):
        u = re.sub(r"\s+", " ", m.group(1)).strip()
        a = re.sub(r"\s+", " ", m.group(2)).strip()
        emo = (m.group(3) or "Bình thường").strip()
        if u and a:
            turns.append({"user": u, "assistant": a, "emotion": emo})
    return turns


def sync_5cd_vietnam_travel() -> list[dict[str, Any]]:
    print("-> Syncing 5CD-AI/travel-multi-turn-chat-gemini ...", flush=True)
    # Sample across multiple offsets to cover diverse Vietnam destinations & hotels
    offsets = [0, 3000, 7000, 12000, 18000, 24000, 30000]
    items: list[dict[str, Any]] = []
    seen_q: set[str] = set()

    for off in offsets:
        try:
            rows = fetch_hf_rows("5CD-AI/travel-multi-turn-chat-gemini", offset=off, length=80)
        except Exception as e:
            print(f"   [warn] offset {off} skipped: {e}", flush=True)
            continue

        for row in rows:
            title = ""
            category = ""
            raw = row.get("raw_content", "")
            if isinstance(raw, str) and raw.startswith("{"):
                try:
                    meta = ast.literal_eval(raw)
                    title = str(meta.get("title", "")).strip()
                    category = str(meta.get("category", "")).strip()
                except Exception:
                    pass
            turns = _parse_5cd_turns(row.get("questions", ""))
            if not turns:
                continue
            for t in turns[:2]:
                q_key = t["user"].lower()[:60]
                if q_key in seen_q:
                    continue
                seen_q.add(q_key)
                items.append(
                    {
                        "source": "huggingface:5CD-AI/travel-multi-turn-chat-gemini",
                        "title": title,
                        "category": category,
                        "emotion": t["emotion"],
                        "user_question": t["user"],
                        "concierge_answer": t["assistant"],
                    }
                )
            if len(items) >= 350:
                break
        if len(items) >= 350:
            break

    out = DATA_DIR / "hf_vietnam_dialogues.json"
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   Saved {len(items)} Vietnamese multi-turn dialogues -> {out.name}", flush=True)
    return items


def sync_bitext_hospitality() -> list[dict[str, Any]]:
    print("-> Syncing bitext/Bitext-hospitality-llm-chatbot-training-dataset ...", flush=True)
    # Sample evenly across all 25,000 rows so we capture every hospitality intent!
    offsets = list(range(0, 25000, 1250))  # 20 slices across all categories
    by_intent: dict[str, list[dict[str, Any]]] = {}
    bad_words = {"fuck", "shit", "damn", "bitch", "asshole", "bastard"}

    for off in offsets:
        try:
            rows = fetch_hf_rows("bitext/Bitext-hospitality-llm-chatbot-training-dataset", offset=off, length=60)
        except Exception as e:
            print(f"   [warn] bitext offset {off} skipped: {e}", flush=True)
            continue

        for row in rows:
            intent = str(row.get("intent", "")).strip()
            category = str(row.get("category", "")).strip()
            instr = str(row.get("instruction", "")).strip()
            resp = str(row.get("response", "")).strip()
            if not intent or not instr or not resp:
                continue
            if any(bw in instr.lower() for bw in bad_words):
                continue
            bucket = by_intent.setdefault(intent, [])
            if len(bucket) >= 6:
                continue
            # Clean template placeholders cleanly
            clean_resp = re.sub(r"\{\{[A-Z0-9_ ]+\}\}", "[thông tin khách sạn]", resp)
            bucket.append(
                {
                    "source": "huggingface:bitext/Bitext-hospitality-llm-chatbot-training-dataset",
                    "intent": intent,
                    "category": category,
                    "customer_query": instr,
                    "playbook_response": clean_resp,
                }
            )

    items = [item for bucket in by_intent.values() for item in bucket]
    out = DATA_DIR / "hf_hospitality_playbooks.json"
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   Saved {len(items)} playbooks across {len(by_intent)} intents -> {out.name}", flush=True)
    return items


def sync_tripadvisor_vietnam() -> list[dict[str, Any]]:
    print("-> Syncing hienbm/tripadvisor_vietnam ...", flush=True)
    offsets = [0, 2500, 5000, 8000, 11000, 14000, 17000]
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    for off in offsets:
        try:
            rows = fetch_hf_rows("hienbm/tripadvisor_vietnam", offset=off, length=60)
        except Exception as e:
            print(f"   [warn] tripadvisor offset {off} skipped: {e}", flush=True)
            continue

        for row in rows:
            lang = str(row.get("language", "")).strip().lower()
            text = str(row.get("input", "")).strip()
            if len(text) < 80 or len(text) > 1200:
                continue
            key = text[:80].lower()
            if key in seen:
                continue
            seen.add(key)
            items.append(
                {
                    "source": "huggingface:hienbm/tripadvisor_vietnam",
                    "language": lang or "unknown",
                    "review": re.sub(r"\s+", " ", text),
                }
            )
            if len(items) >= 250:
                break
        if len(items) >= 250:
            break

    out = DATA_DIR / "hf_tripadvisor_vn.json"
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   Saved {len(items)} Vietnam TripAdvisor reviews -> {out.name}", flush=True)
    return items


def main() -> None:
    d1 = sync_5cd_vietnam_travel()
    d2 = sync_bitext_hospitality()
    d3 = sync_tripadvisor_vietnam()

    manifest = {
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "datasets": [
            {
                "id": "5CD-AI/travel-multi-turn-chat-gemini",
                "file": "hf_vietnam_dialogues.json",
                "records": len(d1),
                "purpose": "Hội thoại du lịch & khách sạn tiếng Việt đa lượt (giúp bot nói chuyện tự nhiên, đồng cảm theo ngữ cảnh)",
            },
            {
                "id": "bitext/Bitext-hospitality-llm-chatbot-training-dataset",
                "file": "hf_hospitality_playbooks.json",
                "records": len(d2),
                "purpose": "Kịch bản nghiệp vụ chăm sóc khách hàng khách sạn (đặt/sửa/hủy phòng, check-in/out, hoàn tiền, hóa đơn, hành lý, thú cưng)",
            },
            {
                "id": "hienbm/tripadvisor_vietnam",
                "file": "hf_tripadvisor_vn.json",
                "records": len(d3),
                "purpose": "Đánh giá thực tế của du khách tại Việt Nam từ TripAdvisor",
            },
        ],
    }
    (DATA_DIR / "hf_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nALL HUGGING FACE DATASETS SYNCED SUCCESSFULLY!", flush=True)


if __name__ == "__main__":
    main()
