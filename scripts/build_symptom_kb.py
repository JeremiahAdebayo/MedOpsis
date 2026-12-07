"""Build the symptom knowledge base from pinned public sources.

Downloads the exact releases recorded in sources.json, verifies their SHA-256, and
emits a knowledge base in the shape that ai_services/chat/kb.py validates. Evidence
for each symptom -> condition row is the source annotation itself (the phenotype
term label), so every quote the service returns is verbatim source text rather than
model-generated prose.

Output defaults to approval_status "draft", which the loader refuses to serve. An
approval only happens when a named reviewer signs off:

    python scripts/build_symptom_kb.py --approve-by "Dr. A. Reviewer"

Usage:
    python scripts/build_symptom_kb.py [--out PATH] [--cache DIR] [--approve-by NAME]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "ai_services/medical_knowledge/sources.json"
DEFAULT_OUT = ROOT / "ai_services/medical_knowledge/symptom_kb.json"
DEFAULT_CACHE = ROOT / ".kb-cache"

OBOLIB = "http://purl.obolibrary.org/obo/"

# HPO frequency term to a 0-1 strength, so the ranker can weigh likely signs above rare ones.
FREQUENCY_STRENGTH = {
    "HP:0040280": 1.00,  # obligate
    "HP:0040281": 0.90,  # very frequent
    "HP:0040282": 0.70,  # frequent
    "HP:0040283": 0.40,  # occasional
    "HP:0040284": 0.15,  # very rare
}
DEFAULT_STRENGTH = 0.50

# Aspect C is clinical course (onset, progression), not an observable sign, so it is excluded.
KEPT_ASPECTS = {"P", "M"}


def fetch(source: dict, cache: Path) -> Path:
    """Return the cached file, downloading it only when absent. Hash always verified."""
    path = cache / f"{source['id']}.bin"
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        print(f"downloading {source['title']} ...", file=sys.stderr)
        with urllib.request.urlopen(source["url"], timeout=120) as response:
            path.write_bytes(response.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != source["sha256"]:
        raise SystemExit(
            f"{source['id']}: SHA-256 mismatch. The published release changed; "
            f"update sources.json deliberately instead of ingesting it silently.\n"
            f"  expected {source['sha256']}\n  actual   {digest}"
        )
    return path


def term_labels(hp_json: Path) -> dict[str, str]:
    labels: dict[str, str] = {}
    for graph in json.loads(hp_json.read_text(encoding="utf-8")).get("graphs", []):
        for node in graph.get("nodes", []):
            if node.get("type") != "CLASS" or not node.get("lbl"):
                continue
            labels[str(node.get("id", "")).replace(OBOLIB, "")] = node["lbl"].strip()
    if not labels:
        raise SystemExit("hp.json contained no labelled terms")
    return labels


def annotation_rows(hpoa: Path, labels: dict[str, str]) -> list[dict]:
    rows: list[dict] = []
    for line in hpoa.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 12 or fields[0] == "database_id":
            continue
        disease_id, disease_name, qualifier, hpo_id, reference = fields[:5]
        frequency, aspect = fields[7], fields[10]
        if qualifier == "NOT" or aspect not in KEPT_ASPECTS:
            continue
        label = labels.get(hpo_id.replace(":", "_"))
        if not label:
            continue
        strength = FREQUENCY_STRENGTH.get(frequency, DEFAULT_STRENGTH) if frequency.startswith("HP:") else _ratio(frequency)
        rows.append({
            "condition_id": disease_id.replace(":", "-"),
            "condition_name": disease_name,
            "symptom_id": hpo_id.replace(":", "_"),
            "evidence_quote": label,
            "evidence_text": label,
            "source_id": "hpo",
            "reference": reference,
            "strength": strength,
            "red_flag": False,
        })
    if not rows:
        raise SystemExit("phenotype.hpoa produced no usable rows")
    return rows


def _ratio(frequency: str) -> float:
    """"1/2" style frequencies to a 0-1 strength; unknown formats fall back to the default."""
    numerator, _, denominator = frequency.partition("/")
    try:
        return max(0.0, min(1.0, float(numerator) / float(denominator)))
    except (ValueError, ZeroDivisionError):
        return DEFAULT_STRENGTH


def build(rows: list[dict], manifest: dict, approved_by: str | None) -> dict:
    names: dict[str, str] = {}
    for row in rows:
        names.setdefault(row["condition_id"], row["condition_name"])
    return {
        "version": manifest["sources"][0]["version"],
        "approval_status": "approved" if approved_by else "draft",
        "reviewed_by": approved_by,
        "reviewed_at": None,
        "sources": [{
            "id": source["id"],
            "title": source["title"],
            "url": source["url"],
            "license": source["license"],
        } for source in manifest["sources"] if source["id"] == "hpo"],
        "conditions": [{"id": cid, "name": name} for cid, name in sorted(names.items())],
        "symptoms": [],
        "associations": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--approve-by", default=None, help="reviewer name; omit to emit a draft")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    by_id = {source["id"]: source for source in manifest["sources"]}
    hp_json = fetch(by_id["hpo"], args.cache)
    hpoa = fetch(by_id["hpo-annotations"], args.cache)

    labels = term_labels(hp_json)
    rows = annotation_rows(hpoa, labels)

    # Symptom vocabulary is derived from the rows actually used, so the two never drift.
    used = sorted({row["symptom_id"] for row in rows})
    symptom_names = defaultdict(str, {key.replace("_", ":"): value for key, value in labels.items()})
    kb = build(rows, manifest, args.approve_by)
    kb["symptoms"] = [
        {
            "id": sid,
            "label": symptom_names[sid.replace("_", ":")],
            "language": "en",
            "synonyms": [],
        }
        for sid in used
    ]
    kb["conditions"] = [{"id": cid, "name": name} for cid, name in sorted({row["condition_id"]: row["condition_name"] for row in rows}.items())]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(kb, separators=(",", ":")), encoding="utf-8")

    size_mb = args.out.stat().st_size / 1048576
    print(
        f"{args.out}: {len(kb['conditions'])} conditions, {len(kb['symptoms'])} symptoms, "
        f"{len(rows)} associations, {size_mb:.1f} MB, approval_status={kb['approval_status']}",
        file=sys.stderr,
    )

    # Self-check: the emitted file must load through the service's own validator.
    sys.path.insert(0, str(ROOT))
    from ai_services.chat import kb as kb_module

    try:
        kb_module.load_knowledge_base(args.out)
    except kb_module.KnowledgeBaseError as exc:
        if args.approve_by:
            raise SystemExit(f"built file rejected by the loader: {exc}")
        print(f"draft as expected: loader refuses it ({exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
