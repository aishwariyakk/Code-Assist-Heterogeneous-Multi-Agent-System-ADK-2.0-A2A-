# bq-agent

Standalone Bug Database specialist agent built with **ADK (Python)** and **`agents-cli`**, exposed over the **A2A protocol**, and deployed to **GKE Autopilot**.

It answers *"Have we seen this software problem before, and how was it fixed?"* by running semantic vector search (`text-embedding-004` + BigQuery `VECTOR_SEARCH` with cosine distance) over the read-only `code_assist_bugs.known_bugs` BigQuery table (`us-central1`) and returning grounded incident summaries citing each `bug_id`.

## Configuration

Copy `.env.example` to `.env`:

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `GOOGLE_CLOUD_PROJECT` | `your-gcp-project-id` | GCP project hosting Vertex AI and BigQuery. |
| `GOOGLE_CLOUD_LOCATION` | `global` | Endpoint location for Gemini model calls. |
| `GOOGLE_GENAI_USE_ENTERPRISE` / `GOOGLE_GENAI_USE_VERTEXAI` | `true` / `True` | Authenticate via Application Default Credentials (no key files). |
| `MODEL` | `gemini-3.5-flash` | Gemini model ID read dynamically from configuration. |
| `BQ_DATASET` | `code_assist_bugs` | BigQuery dataset containing the incident knowledge base. |
| `BQ_TABLE` | `known_bugs` | BigQuery table storing incidents and `description_embedding` (`ARRAY<FLOAT64>`). |
| `BQ_LOCATION` | `us-central1` | Region for `text-embedding-004` calls and BigQuery `VECTOR_SEARCH` jobs. |
| `EMBEDDING_MODEL` | `text-embedding-004` | 768-dimensional embedding model matching stored vectors. |

## Tool: `find_similar_bugs`

- **Signature:** `find_similar_bugs(query: str) -> str`
- Embeds `query` with `text-embedding-004` in `us-central1` and queries `code_assist_bugs.known_bugs` via read-only `VECTOR_SEARCH(..., top_k => 3, distance_type => 'COSINE')` ordered by ascending cosine distance using a `FLOAT64` array query parameter.
- Returns `bug_id`, `title`, `cosine_distance`, `description`, and `resolution` for each match, a clear `"No similar bugs found"` message when no rows match, and a graceful degradation message on transient Vertex AI or BigQuery errors.

## A2A Interface

- **Agent Card:** `{APP_URL}/a2a/app/.well-known/agent-card.json` (also served at `{APP_URL}/.well-known/agent-card.json`)
- **JSON-RPC Endpoint:** `{APP_URL}/a2a/app`
- **Single Skill:** `find_similar_bugs` (*Semantic Bug Database Search*) with example query `"FastAPI returns a 500 on startup after a dependency bump."`

## Local Development, Testing & Evaluation

```bash
agents-cli install
uv run pytest tests/unit tests/integration
agents-cli lint
agents-cli eval run
agents-cli eval run --dataset tests/eval/holdout-dataset.json
```

## GKE Deployment

Terraform (`deployment/terraform/single-project/`) provisions:
- GKE Autopilot cluster `bq-agent` in `us-central1` with an **external** `LoadBalancer` service on port `8080`.
- GCP service account `bq-agent-app` granted `roles/bigquery.jobUser`, `roles/bigquery.dataViewer`, and `roles/aiplatform.user`, bound via Workload Identity to Kubernetes SA `bq-agent/bq-agent`.

Deploy and verify:

```bash
agents-cli deploy --no-confirm-project
agents-cli run --url http://<EXTERNAL_LB_IP>:8080 --mode a2a "FastAPI returns a 500 on startup after a dependency bump."
```
