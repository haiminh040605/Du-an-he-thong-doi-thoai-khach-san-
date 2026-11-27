import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.memory_manager import normalize_vi


class HybridHotelRAG:
    def __init__(
        self,
        hotels_csv_path: Path,
        faq_json_path: Path,
        travel_guide_json_path: Path,
        hf_dialogues_path: Path | None = None,
        hf_playbooks_path: Path | None = None,
        hf_tripadvisor_path: Path | None = None,
        hf_manifest_path: Path | None = None,
    ) -> None:
        self.hotels: list[dict[str, Any]] = []
        self.hotels_by_id: dict[str, dict[str, Any]] = {}
        self.faqs: list[dict[str, Any]] = []
        self.travel_guides: list[dict[str, Any]] = []
        self.hf_dialogues: list[dict[str, Any]] = []
        self.hf_playbooks: list[dict[str, Any]] = []
        self.hf_tripadvisor: list[dict[str, Any]] = []
        self.hf_manifest: dict[str, Any] = {}

        self._load_datasets(
            hotels_csv_path,
            faq_json_path,
            travel_guide_json_path,
            hf_dialogues_path,
            hf_playbooks_path,
            hf_tripadvisor_path,
            hf_manifest_path,
        )
        self._build_indices()

    def _load_datasets(
        self,
        hotels_csv_path: Path,
        faq_json_path: Path,
        travel_guide_json_path: Path,
        hf_dialogues_path: Path | None,
        hf_playbooks_path: Path | None,
        hf_tripadvisor_path: Path | None,
        hf_manifest_path: Path | None,
    ) -> None:
        with open(hotels_csv_path, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                hotel = {
                    "hotel_id": (row.get("hotel_id") or "").strip(),
                    "name": (row.get("name") or "").strip(),
                    "city": (row.get("city") or "").strip(),
                    "region": (row.get("region") or "").strip(),
                    "district": (row.get("district") or "").strip(),
                    "address": (row.get("address") or "").strip(),
                    "stars": int(row.get("stars") or 0),
                    "price_vnd": int(row.get("price_vnd") or 0),
                    "price_display": (row.get("price_display") or "").strip(),
                    "room_types": (row.get("room_types") or "").strip(),
                    "amenities": (row.get("amenities") or "").strip(),
                    "nearby": (row.get("nearby") or "").strip(),
                    "policy": (row.get("policy") or "").strip(),
                    "description": (row.get("description") or "").strip(),
                }
                hotel["_norm_blob"] = normalize_vi(
                    f"{hotel['hotel_id']} {hotel['name']} {hotel['city']} {hotel['region']} "
                    f"{hotel['district']} {hotel['address']} {hotel['stars']} sao "
                    f"{hotel['room_types']} {hotel['amenities']} {hotel['nearby']} "
                    f"{hotel['policy']} {hotel['description']}"
                )
                hotel["_norm_city"] = normalize_vi(hotel["city"])
                hotel["_norm_region"] = normalize_vi(hotel["region"])
                hotel["_norm_name"] = normalize_vi(hotel["name"])
                self.hotels.append(hotel)
                self.hotels_by_id[hotel["hotel_id"]] = hotel

        if faq_json_path.exists():
            self.faqs = json.loads(faq_json_path.read_text(encoding="utf-8"))
        if travel_guide_json_path.exists():
            self.travel_guides = json.loads(travel_guide_json_path.read_text(encoding="utf-8"))
        if hf_dialogues_path and hf_dialogues_path.exists():
            self.hf_dialogues = json.loads(hf_dialogues_path.read_text(encoding="utf-8"))
        if hf_playbooks_path and hf_playbooks_path.exists():
            raw_pb = json.loads(hf_playbooks_path.read_text(encoding="utf-8"))
            import re as _re
            for item in raw_pb:
                item["playbook_response"] = _re.sub(r"\{\{[^}]+\}\}", "Haibooking", item.get("playbook_response", ""))
            self.hf_playbooks = raw_pb
        if hf_tripadvisor_path and hf_tripadvisor_path.exists():
            self.hf_tripadvisor = json.loads(hf_tripadvisor_path.read_text(encoding="utf-8"))
        if hf_manifest_path and hf_manifest_path.exists():
            self.hf_manifest = json.loads(hf_manifest_path.read_text(encoding="utf-8"))

    def _build_indices(self) -> None:
        # 1. Hotel Hybrid Index (BM25 + TF-IDF)
        hotel_docs = [h["_norm_blob"] for h in self.hotels]
        self._hotel_bm25 = BM25Okapi([doc.split() for doc in hotel_docs])
        self._hotel_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        self._hotel_matrix = self._hotel_tfidf.fit_transform(hotel_docs)

        # 2. Curated Concierge FAQ Index
        faq_docs = [
            normalize_vi(
                f"{item['category']} {item['title']} {' '.join(item.get('keywords', []))} {item['content']}"
            )
            for item in self.faqs
        ]
        self._faq_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        self._faq_matrix = self._faq_tfidf.fit_transform(faq_docs) if faq_docs else None

        # 3. Curated Vietnam Travel Guide Index
        guide_docs = [
            normalize_vi(
                f"{g['city']} {g['region']} {g['best_season']} {g['area_tips']} "
                f"{g['must_try_food']} {g['highlights']}"
            )
            for g in self.travel_guides
        ]
        self._guide_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        self._guide_matrix = self._guide_tfidf.fit_transform(guide_docs) if guide_docs else None

        # 4. Hugging Face: 5CD-AI/travel-multi-turn-chat-gemini
        hf_dlg_docs = [
            normalize_vi(f"{d.get('category', '')} {d.get('title', '')} {d.get('user_question', '')} {d.get('concierge_answer', '')}")
            for d in self.hf_dialogues
        ]
        self._hf_dlg_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        self._hf_dlg_matrix = self._hf_dlg_tfidf.fit_transform(hf_dlg_docs) if hf_dlg_docs else None

        # 5. Hugging Face: bitext/Bitext-hospitality-llm-chatbot-training-dataset
        # Enrich with Vietnamese intent aliases so Vietnamese queries match English hospitality playbooks too!
        intent_vi_map = {
            "book_hotel": "dat phong book phong giu phong chot phong dat khach san",
            "cancel_reservation": "huy phong huy don dat phong hoan tien",
            "change_reservation": "doi ngay doi phong thay doi dat phong",
            "check_in": "nhan phong check in nhan phong som",
            "check_out": "tra phong check out tra phong muon",
            "invoices": "hoa don vat xuat hoa don bien lai",
            "get_refund": "hoan tien refund huy phong",
            "store_luggage": "gui hanh ly ky gui do",
            "pet_policy": "thu cung cho meo mang theo thu cung",
            "parking": "bai do xe gui xe o to",
            "airport_shuttle": "dua don san bay xe trung chuyen shuttle",
            "room_service": "dich vu phong goi do an room service",
            "check_reservation": "kiem tra don dat phong ma dat phong",
            "payment": "thanh toan dat coc the tin dung chuyen khoan",
        }
        hf_pb_docs = [
            normalize_vi(
                f"{p.get('intent', '')} {intent_vi_map.get(p.get('intent', ''), '')} "
                f"{p.get('category', '')} {p.get('customer_query', '')} {p.get('playbook_response', '')}"
            )
            for p in self.hf_playbooks
        ]
        self._hf_pb_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        self._hf_pb_matrix = self._hf_pb_tfidf.fit_transform(hf_pb_docs) if hf_pb_docs else None

        # 6. Hugging Face: hienbm/tripadvisor_vietnam
        hf_rev_docs = [normalize_vi(r.get("review", "")) for r in self.hf_tripadvisor]
        self._hf_rev_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        self._hf_rev_matrix = self._hf_rev_tfidf.fit_transform(hf_rev_docs) if hf_rev_docs else None

    def stats(self) -> dict[str, Any]:
        cities = sorted({h["city"] for h in self.hotels})
        regions = sorted({h["region"] for h in self.hotels})
        return {
            "total_hotels": len(self.hotels),
            "total_cities": len(cities),
            "regions": regions,
            "total_faqs": len(self.faqs),
            "total_travel_guides": len(self.travel_guides),
            "hf_dialogues": len(self.hf_dialogues),
            "hf_playbooks": len(self.hf_playbooks),
            "hf_tripadvisor": len(self.hf_tripadvisor),
            "hf_datasets": self.hf_manifest.get("datasets", []),
        }

    def retrieve(
        self,
        query: str,
        *,
        intent: str = "hotel_search",
        filters: dict[str, Any] | None = None,
        pinned_hotel_ids: list[str] | None = None,
        last_hotels: list[dict[str, Any]] | None = None,
        top_k_hotels: int = 4,
        top_k_knowledge: int = 2,
    ) -> dict[str, Any]:
        filters = filters or {}
        pinned_hotel_ids = pinned_hotel_ids or []
        last_hotels = last_hotels or []
        norm_q = normalize_vi(query)

        # Lightweight fast-path for greetings / thanks / payment / status / cancel (ZERO noisy bitext website templates!)
        if intent in ("greeting", "thanks", "booking_status", "booking_cancel", "payment_options", "payment_transfer", "payment_cash", "payment_completed"):
            return {
                "hotels": [],
                "faqs": [],
                "travel_guides": [],
                "hf_dialogues": [],
                "hf_playbooks": [],
                "hf_reviews": [],
                "relaxed_note": "",
            }

        # For booking intent: ONLY focus on selected/pinned hotel(s) — NEVER inject generic bitext templates that tell users to visit external websites!
        if intent in ("booking", "booking_confirm"):
            focused_hotels: list[dict[str, Any]] = []
            for hid in pinned_hotel_ids:
                if hid in self.hotels_by_id:
                    focused_hotels.append(self._clean_hotel(self.hotels_by_id[hid], 5.0))
            if not focused_hotels and last_hotels:
                for lh in last_hotels[:3]:
                    hid = lh.get("hotel_id")
                    if hid in self.hotels_by_id:
                        focused_hotels.append(self._clean_hotel(self.hotels_by_id[hid], 3.0))
            return {
                "hotels": focused_hotels,
                "faqs": [],
                "travel_guides": [],
                "hf_dialogues": [],
                "hf_playbooks": [],
                "hf_reviews": [],
                "relaxed_note": "",
            }

        # --- Hybrid scoring across 724 hotels ---
        q_tokens = norm_q.split()
        bm25_scores = np.array(self._hotel_bm25.get_scores(q_tokens), dtype=float)
        if bm25_scores.max() > 0:
            bm25_scores = bm25_scores / bm25_scores.max()

        q_vec = self._hotel_tfidf.transform([norm_q])
        tfidf_scores = cosine_similarity(q_vec, self._hotel_matrix).flatten()
        if tfidf_scores.max() > 0:
            tfidf_scores = tfidf_scores / tfidf_scores.max()

        combined = 0.55 * bm25_scores + 0.45 * tfidf_scores

        city_filter = normalize_vi(filters["city"]) if filters.get("city") else None
        region_filter = normalize_vi(filters["region"]) if filters.get("region") else None
        stars_filter = filters.get("stars")
        budget_max = filters.get("budget_max")
        budget_min = filters.get("budget_min")
        price_intent = filters.get("price_intent")
        amenities_filter = [normalize_vi(a) for a in filters.get("amenities", [])]

        scored_hotels: list[tuple[float, dict[str, Any]]] = []
        for idx, h in enumerate(self.hotels):
            score = float(combined[idx])

            if h["hotel_id"] in pinned_hotel_ids:
                score += 3.0
            elif len(h["_norm_name"]) >= 5 and h["_norm_name"] in norm_q:
                score += 2.5

            if city_filter:
                if city_filter in h["_norm_city"]:
                    score += 2.0
                elif h["hotel_id"] not in pinned_hotel_ids:
                    continue

            if region_filter and not city_filter:
                if region_filter in h["_norm_region"]:
                    score += 0.6
                elif h["hotel_id"] not in pinned_hotel_ids:
                    continue

            if stars_filter:
                if h["stars"] == stars_filter:
                    score += 0.4
                elif h["hotel_id"] not in pinned_hotel_ids:
                    continue

            if budget_max and h["price_vnd"] > budget_max and h["hotel_id"] not in pinned_hotel_ids:
                continue
            if budget_min and h["price_vnd"] < budget_min and h["hotel_id"] not in pinned_hotel_ids:
                continue

            for am in amenities_filter:
                tokens = [t for t in am.split() if len(t) >= 3]
                if any(t in h["_norm_blob"] for t in tokens):
                    score += 0.25

            if len(h["description"]) > 110:
                score += 0.08

            scored_hotels.append((score, h))

        relaxed_note = ""
        if not scored_hotels and (budget_max or budget_min or stars_filter):
            relaxed_note = "Không có khách sạn khớp tuyệt đối 100% mọi điều kiện lọc; dưới đây là các lựa chọn gần sát nhất."
            for idx, h in enumerate(self.hotels):
                if city_filter and city_filter not in h["_norm_city"]:
                    continue
                if region_filter and not city_filter and region_filter not in h["_norm_region"]:
                    continue
                score = float(combined[idx])
                if budget_max:
                    diff = abs(h["price_vnd"] - budget_max) / max(budget_max, 1)
                    score += max(0.0, 0.5 - diff)
                scored_hotels.append((score, h))

        if price_intent == "cheaper":
            scored_hotels.sort(key=lambda x: (-int(x[1]["hotel_id"] in pinned_hotel_ids), x[1]["price_vnd"], -x[0]))
        elif price_intent == "luxury":
            scored_hotels.sort(key=lambda x: (-int(x[1]["hotel_id"] in pinned_hotel_ids), -x[1]["price_vnd"], -x[0]))
        else:
            scored_hotels.sort(key=lambda x: -x[0])

        limit_hotels = 2 if intent == "policy_faq" and not pinned_hotel_ids else top_k_hotels
        top_hotels = [self._clean_hotel(h, score) for score, h in scored_hotels[:limit_hotels]]

        guide_q = norm_q + (" " + city_filter if city_filter else "")
        # Only include HF dialogues/reviews when no strict city filter is active (prevents off-city Saigon leakage!)
        hf_dlgs = [] if city_filter else self._search_hf_dialogues(norm_q, 2)
        hf_revs = [] if city_filter else self._search_hf_reviews(guide_q, 1)

        return {
            "hotels": top_hotels,
            "faqs": self._search_faqs(norm_q, top_k_knowledge),
            "travel_guides": self._search_guides(guide_q, 1),
            "hf_dialogues": hf_dlgs,
            "hf_playbooks": [] if intent == "hotel_search" else self._search_hf_playbooks(norm_q, 2),
            "hf_reviews": hf_revs,
            "relaxed_note": relaxed_note,
        }

    def _search_faqs(self, norm_q: str, top_k: int) -> list[dict[str, Any]]:
        if self._faq_matrix is None or top_k <= 0:
            return []
        sims = cosine_similarity(self._faq_tfidf.transform([norm_q]), self._faq_matrix).flatten()
        out = []
        for idx in np.argsort(-sims)[:top_k]:
            if sims[idx] >= 0.08:
                item = dict(self.faqs[idx])
                item["score"] = round(float(sims[idx]), 3)
                out.append(item)
        return out

    def _search_guides(self, norm_q: str, top_k: int) -> list[dict[str, Any]]:
        if self._guide_matrix is None or top_k <= 0:
            return []
        sims = cosine_similarity(self._guide_tfidf.transform([norm_q]), self._guide_matrix).flatten()
        out = []
        for idx in np.argsort(-sims)[:top_k]:
            if sims[idx] >= 0.10:
                item = dict(self.travel_guides[idx])
                item["score"] = round(float(sims[idx]), 3)
                out.append(item)
        return out

    def _search_hf_dialogues(self, norm_q: str, top_k: int) -> list[dict[str, Any]]:
        if self._hf_dlg_matrix is None or top_k <= 0:
            return []
        sims = cosine_similarity(self._hf_dlg_tfidf.transform([norm_q]), self._hf_dlg_matrix).flatten()
        out = []
        for idx in np.argsort(-sims)[:top_k]:
            if sims[idx] >= 0.08:
                item = dict(self.hf_dialogues[idx])
                item["score"] = round(float(sims[idx]), 3)
                out.append(item)
        return out

    def _search_hf_playbooks(self, norm_q: str, top_k: int) -> list[dict[str, Any]]:
        if self._hf_pb_matrix is None or top_k <= 0:
            return []
        sims = cosine_similarity(self._hf_pb_tfidf.transform([norm_q]), self._hf_pb_matrix).flatten()
        out = []
        for idx in np.argsort(-sims)[:top_k]:
            if sims[idx] >= 0.08:
                item = dict(self.hf_playbooks[idx])
                item["score"] = round(float(sims[idx]), 3)
                out.append(item)
        return out

    def _search_hf_reviews(self, norm_q: str, top_k: int) -> list[dict[str, Any]]:
        if self._hf_rev_matrix is None or top_k <= 0:
            return []
        sims = cosine_similarity(self._hf_rev_tfidf.transform([norm_q]), self._hf_rev_matrix).flatten()
        out = []
        for idx in np.argsort(-sims)[:top_k]:
            if sims[idx] >= 0.10:
                item = dict(self.hf_tripadvisor[idx])
                item["score"] = round(float(sims[idx]), 3)
                out.append(item)
        return out

    def search_catalog(
        self,
        q: str = "",
        city: str = "",
        stars: int | None = None,
        max_price: int | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        filters: dict[str, Any] = {}
        if city:
            filters["city"] = city
        if stars:
            filters["stars"] = stars
        if max_price:
            filters["budget_max"] = max_price
        res = self.retrieve(q or city or "khach san", filters=filters, top_k_hotels=limit, top_k_knowledge=0)
        return res["hotels"]

    @staticmethod
    def _clean_hotel(h: dict[str, Any], score: float) -> dict[str, Any]:
        return {
            "hotel_id": h["hotel_id"],
            "name": h["name"],
            "city": h["city"],
            "region": h["region"],
            "district": h["district"],
            "address": h["address"],
            "stars": h["stars"],
            "price_vnd": h["price_vnd"],
            "price_display": h["price_display"],
            "room_types": h["room_types"],
            "amenities": h["amenities"],
            "nearby": h["nearby"],
            "policy": h["policy"],
            "description": h["description"],
            "score": round(score, 3),
        }
