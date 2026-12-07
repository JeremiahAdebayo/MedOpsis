"""Curated symptom -> condition knowledge base with fail-closed, grounded answers.

A differential is assembled only from approved KB rows, each backed by a verbatim
evidence quote verified to be present in that row's source passage. Content is never
invented from model priors; when the KB cannot support an answer the call declines or
asks for clarification instead of guessing.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

DISCLAIMER = (
    "Educational information only - not a diagnosis or medical advice. "
    "If symptoms are severe, worsening, or include red-flag signs, seek urgent care."
)

DEFAULT_KB_PATH = Path("ai_services/medical_knowledge/symptom_kb.json")
_MIN_SCORE = 0.34
_CLARIFY_MIN_SCORE = 0.18
_MAX_CANDIDATES = 3

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return [str(x) for x in parsed] if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(x) for x in value if str(x).strip()]
    return []


class KnowledgeBaseError(RuntimeError):
    """The approved knowledge base is missing, malformed, or not approved."""


@dataclass(frozen=True)
class Evidence:
    quote: str
    source_id: str
    source_title: str
    url: str | None
    license: str | None


@dataclass(frozen=True)
class Candidate:
    condition: str
    condition_id: str
    matched_symptoms: tuple[str, ...]
    evidence: Evidence
    score: float
    confidence: str
    red_flag: bool = False
    urgent_guidance: str | None = None


@dataclass(frozen=True)
class Differential:
    status: str  # answered | declined | clarify
    language: str
    candidates: tuple[Candidate, ...] = ()
    red_flags: tuple[dict[str, str], ...] = ()
    clarifying_questions: tuple[str, ...] = ()
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "language": self.language,
            "candidates": [
                {
                    "condition": c.condition,
                    "condition_id": c.condition_id,
                    "matched_symptoms": list(c.matched_symptoms),
                    "evidence": {
                        "quote": c.evidence.quote,
                        "source_id": c.evidence.source_id,
                        "source_title": c.evidence.source_title,
                        "url": c.evidence.url,
                        "license": c.evidence.license,
                    },
                    "confidence": c.confidence,
                    "red_flag": c.red_flag,
                    "urgent_guidance": c.urgent_guidance,
                }
                for c in self.candidates
            ],
            "red_flags": list(self.red_flags),
            "clarifying_questions": list(self.clarifying_questions),
            "disclaimer": self.disclaimer,
        }


@dataclass(frozen=True)
class _Symptom:
    id: str
    label: str
    language: str
    synonyms: tuple[str, ...]

    def phrases(self) -> tuple[str, ...]:
        return (self.label, *self.synonyms)


@dataclass(frozen=True)
class _Association:
    condition_id: str
    condition_name: str
    symptom_id: str
    symptom_label: str
    evidence_text: str
    evidence_quote: str
    evidence: Evidence
    strength: float
    red_flag: bool
    urgent_guidance: str | None
    tf: dict[str, float]
    norm: float


class KnowledgeBase:
    def __init__(self, raw: Mapping[str, Any]):
        if raw.get("approval_status") != "approved":
            raise KnowledgeBaseError("knowledge base is not approved")
        self._conditions: dict[str, str] = {}
        self._symptoms: dict[str, _Symptom] = {}
        self._sources: dict[str, dict[str, Any]] = {}
        self._associations: list[_Association] = []
        self._idf: dict[str, float] = {}
        self._build(raw)

    # ---- construction -------------------------------------------------
    def _build(self, raw: Mapping[str, Any]) -> None:
        for source in raw.get("sources", []):
            self._sources[str(source["id"])] = {
                "title": str(source.get("title", source["id"])),
                "url": source.get("url"),
                "license": source.get("license"),
            }
        for condition in raw.get("conditions", []):
            self._conditions[str(condition["id"])] = str(condition["name"])
        for symptom in raw.get("symptoms", []):
            self._symptoms[str(symptom["id"])] = _Symptom(
                id=str(symptom["id"]),
                label=str(symptom["label"]),
                language=str(symptom.get("language", "en")),
                synonyms=tuple(_as_list(symptom.get("synonyms"))),
            )

        documents: list[tuple[_Association, dict[str, float]]] = []
        for item in raw.get("associations", []):
            if item.get("curation_status", "approved") != "approved":
                continue
            condition_id = str(item["condition_id"])
            symptom_id = str(item["symptom_id"])
            if condition_id not in self._conditions or symptom_id not in self._symptoms:
                raise KnowledgeBaseError(f"association references unknown ids: {condition_id}/{symptom_id}")
            source_id = str(item["source_id"])
            source = self._sources.get(source_id)
            if source is None:
                raise KnowledgeBaseError(f"association references unknown source: {source_id}")
            quote = _norm(item["evidence_quote"])
            passage = _norm(item["evidence_text"])
            if not quote or quote not in passage:
                raise KnowledgeBaseError("evidence quote is not contained in its source passage")
            symptom = self._symptoms[symptom_id]
            evidence = Evidence(
                quote=str(item["evidence_quote"]),
                source_id=source_id,
                source_title=source["title"],
                url=source["url"],
                license=source["license"],
            )
            terms = _tokens(
                f"{condition_id} {self._conditions[condition_id]} {symptom.label} "
                f"{' '.join(symptom.synonyms)} {item['evidence_text']}"
            )
            tf: dict[str, float] = {}
            for term in terms:
                tf[term] = tf.get(term, 0.0) + 1.0
            documents.append((
                _Association(
                    condition_id=condition_id,
                    condition_name=self._conditions[condition_id],
                    symptom_id=symptom_id,
                    symptom_label=symptom.label,
                    evidence_text=passage,
                    evidence_quote=quote,
                    evidence=evidence,
                    strength=float(item.get("strength", 0.5)),
                    red_flag=bool(item.get("red_flag", False)),
                    urgent_guidance=item.get("urgent_guidance"),
                    tf={},
                    norm=0.0,
                ),
                tf,
            ))

        if not documents:
            raise KnowledgeBaseError("knowledge base has no approved associations")

        df: dict[str, int] = {}
        for _, tf in documents:
            for term in tf:
                df[term] = df.get(term, 0) + 1
        total = len(documents)
        self._idf = {term: math.log(1 + total / (1 + count)) for term, count in df.items()}

        built: list[_Association] = []
        for association, tf in documents:
            weighted = {term: (1.0 + math.log(count)) * self._idf.get(term, 0.0) for term, count in tf.items()}
            norm = math.sqrt(sum(weight * weight for weight in weighted.values()))
            object.__setattr__(association, "tf", weighted)
            object.__setattr__(association, "norm", norm)
            built.append(association)
        self._associations = built

    # ---- matching -----------------------------------------------------
    @staticmethod
    def _synonym_hit(query_lower: str, query_tokens: set[str], synonym: str) -> bool:
        phrase = _norm(synonym)
        if not phrase:
            return False
        return phrase in query_lower if " " in phrase else phrase in query_tokens

    def _matched_symptom_ids(self, query_lower: str, query_tokens: set[str]) -> set[str]:
        matched: set[str] = set()
        for symptom in self._symptoms.values():
            if any(self._synonym_hit(query_lower, query_tokens, phrase) for phrase in symptom.phrases()):
                matched.add(symptom.id)
        return matched

    def _query_vector(self, query_tokens: set[str]) -> dict[str, float]:
        weights: dict[str, float] = {}
        for term in query_tokens:
            idf = self._idf.get(term, 0.0)
            if idf:
                weights[term] = idf
        return weights

    def _cosine(self, q_vec: Mapping[str, float], doc: _Association) -> float:
        if doc.norm <= 0:
            return 0.0
        q_norm = math.sqrt(sum(weight * weight for weight in q_vec.values()))
        if q_norm == 0:
            return 0.0
        dot = sum(weight * doc.tf.get(term, 0.0) for term, weight in q_vec.items())
        return dot / (q_norm * doc.norm)

    # ---- public API ---------------------------------------------------
    def search(self, query: str, language: str = "en") -> Differential:
        query_lower = _norm(query)
        query_tokens = set(_tokens(query_lower))
        if not query_tokens:
            return self._decline(language)

        matched_ids = self._matched_symptom_ids(query_lower, query_tokens)
        if not matched_ids:
            return self._decline(language)

        q_vec = self._query_vector(query_tokens)
        by_condition: dict[str, list[_Association]] = {}
        for association in self._associations:
            if association.symptom_id in matched_ids:
                by_condition.setdefault(association.condition_id, []).append(association)

        candidates: list[Candidate] = []
        red_flags: dict[str, dict[str, str]] = {}
        for condition_id, rows in by_condition.items():
            matched_rows = [row for row in rows if row.symptom_id in matched_ids]
            if not matched_rows:
                continue
            evidence_row = max(matched_rows, key=lambda row: (self._cosine(q_vec, row), row.strength))
            sim = self._cosine(q_vec, evidence_row)
            n_matched = len({row.symptom_id for row in matched_rows})
            best_strength = max(row.strength for row in matched_rows)
            score = 0.45 * (n_matched / len(matched_ids)) + 0.35 * sim + 0.20 * best_strength
            if score < _MIN_SCORE:
                continue
            matched_symptoms = tuple(
                dict.fromkeys(self._symptoms[row.symptom_id].label for row in matched_rows)
            )
            confidence = "high" if score >= 0.60 and n_matched >= 2 else ("moderate" if score >= 0.45 else "low")
            red_rows = [row for row in matched_rows if row.red_flag]
            candidates.append(
                Candidate(
                    condition=evidence_row.condition_name,
                    condition_id=condition_id,
                    matched_symptoms=matched_symptoms,
                    evidence=evidence_row.evidence,
                    score=round(score, 4),
                    confidence=confidence,
                    red_flag=bool(red_rows),
                    urgent_guidance=red_rows[0].urgent_guidance if red_rows else None,
                )
            )
            if red_rows:
                red_flags[condition_id] = {
                    "condition": evidence_row.condition_name,
                    "text": red_rows[0].urgent_guidance or "This condition may require urgent medical attention.",
                    "urgent_guidance": red_rows[0].urgent_guidance or "Seek urgent care.",
                }

        if not candidates:
            return self._clarify(language)

        candidates.sort(key=lambda c: c.score, reverse=True)
        candidates = candidates[:_MAX_CANDIDATES]
        if candidates[0].score < _CLARIFY_MIN_SCORE:
            return self._clarify(language)
        return Differential(
            status="answered",
            language=language,
            candidates=tuple(candidates),
            red_flags=tuple(red_flags.values()),
        )

    def _decline(self, language: str) -> Differential:
        return Differential(status="declined", language=language)

    def _clarify(self, language: str) -> Differential:
        return Differential(
            status="clarify",
            language=language,
            clarifying_questions=(
                "Could you describe the main symptoms and how long you have had them?",
            ),
        )


# ---- loading / caching -------------------------------------------------
_cache: dict[tuple[str, int, int], KnowledgeBase] = {}
_cache_lock = threading.Lock()


def kb_path() -> Path:
    return Path(os.environ.get("MEDOPSIS_SYMPTOM_KB", str(DEFAULT_KB_PATH)))


def load_knowledge_base(path: Path | str) -> KnowledgeBase:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KnowledgeBaseError("knowledge base file is unreadable") from exc
    if not isinstance(raw, dict):
        raise KnowledgeBaseError("knowledge base must be a JSON object")
    try:
        return KnowledgeBase(raw)
    except (KeyError, TypeError, ValueError) as exc:
        raise KnowledgeBaseError("knowledge base is malformed") from exc


def get_knowledge_base() -> KnowledgeBase:
    path = kb_path()
    try:
        stat = path.stat()
    except OSError as exc:
        raise KnowledgeBaseError("knowledge base file is missing") from exc
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _cache_lock:
        base = _cache.get(key)
        if base is None:
            base = load_knowledge_base(path)
            _cache.clear()
            _cache[key] = base
        return base
