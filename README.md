# MedOpsis

AI-powered optical health-screening and medical-education platform. This branch implements the text-chat and symptom-differential backends only; imaging, voice, and Android are separate workstreams.

Both endpoints are stateless FastAPI routes requiring an app-issued RS256 JWT. Responses are English, Yoruba, Igbo, or Hausa (`en`, `yo`, `ig`, `ha`).

## Endpoints

**`POST /chat`** — free-form chat grounded in a small approved reference pack.

Requires `language`, ordered `messages`, and an optional text-only `screening_report`. The pack is bounded (≤8 sources, ≤4 KB context) and the service returns 503 rather than answering ungrounded. Full contract: [API documentation](docs/api_documentation.md).

**`POST /symptoms/differential`** — symptom → condition differential from the curated knowledge base.

```json
{"language": "en", "symptoms": "fever and headache for three days"}
```

Returns a ranked list (max 3) where every entry carries the condition, the matched symptoms, a verbatim evidence quote, its source id/title/URL/licence, and a `confidence` of `high`/`moderate`/`low`. Three statuses:

| status | meaning |
| --- | --- |
| `answered` | KB rows support the differential |
| `clarify` | weak evidence; response asks for detail instead |
| `declined` | KB does not cover the query; nothing is asserted |

`red_flags` is populated independently of ranking, so urgent guidance surfaces even when the differential is uncertain. Every response carries `disclaimer`.

## The knowledge base

The differential is assembled **only** from approved KB rows. Model priors never produce the answer, and no row can appear without a quote that exists verbatim in its source passage — the loader rejects the whole file otherwise. Missing, malformed, or unapproved KB → `503 kb_unavailable`.

The KB is **generated, not committed.** `.gitignore` excludes both the build cache and `symptom_kb.json`; they are tens of megabytes and change every rebuild.

```
python scripts/build_symptom_kb.py                    # emits approval_status "draft"
python scripts/build_symptom_kb.py --approve-by "Dr. A. Reviewer"
```

Sources are pinned in [`ai_services/medical_knowledge/sources.json`](ai_services/medical_knowledge/sources.json) — exact release URLs plus SHA-256. A hash mismatch aborts the build rather than silently ingesting a different release, so any KB can be reproduced byte-for-byte. A draft build is refused by the loader; `--approve-by` is a deliberate act by a named reviewer.

Build from the current pinned set (HPO 2026-09-01): **12,867 conditions, 11,566 symptoms, 268,257 associations, 72 MB, 7 s load, ~740 MB resident**.

Point the service at a built file with `MEDOPSIS_SYMPTOM_KB=/path/to/symptom_kb.json`. Absent, the endpoint fails closed with 503.

### Known limitations

- **HPO is a rare-disease ontology.** It supplies `condition → phenotype` links and PMIDs but no patient-facing prose, so common queries skew toward rare syndromes (`cough` can surface a cranioectodermal dysplasia). Adding prose sources — MedlinePlus, PubMed abstracts — and weighting primary-care conditions is required before this is fit for general use.
- **Curation is the bottleneck, not code.** Every added source needs a quote that genuinely exists in its passage, or the loader correctly refuses to start.
- **Full-size KB does not fit a small VM.** ~740 MB resident at current scale; SQLite FTS5 is a prerequisite for the full set, not an optimisation.
- **No clinical review has occurred.** The bundled test fixture is synthetic and says so.

## Start

See [setup](docs/setup.md) for environment variables, tests, and the loopback server. Current blockers and where to resume: [HANDOFF.md](HANDOFF.md).

## Status

Backend verified locally: **73 tests passing**, plus a real build of the full KB from pinned sources verified to load and query. Not deployed, not clinically reviewed, not cleared for patient use.

## Licence and attribution

KB sources are CC BY 4.0 (HPO, © Human Phenotype Ontology Consortium). Attribution is required wherever the built KB is redistributed or its content displayed.
