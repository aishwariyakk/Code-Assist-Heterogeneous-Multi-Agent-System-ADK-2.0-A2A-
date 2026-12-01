# Code Assist: Heterogeneous Enterprise Multi-Agent System on Google Cloud

**Code Assist** is an internal production-incident research platform that investigates software errors across heterogeneous enterprise knowledge silos—historical bug databases, internal runbooks, architecture decision records (ADRs), GitHub issues, official cloud documentation, and community Q&A—and synthesizes a single, source-attributed resolution. Built on the **Agent2Agent (A2A)** and **Model Context Protocol (MCP)** standards, it enables specialist agents written in different frameworks (**Google ADK 2.0** and **LangGraph**) and hosted across **Vertex AI Agent Runtime**, **Cloud Run**, and **Google Kubernetes Engine (GKE)** to interoperate seamlessly behind **Gemini Enterprise** with persistent per-user memory via **Vertex AI Memory Bank**.

---

## High-Level Design (HLD) Architecture

```mermaid
flowchart TB
    %% User & Enterprise Entrypoint
    User(["Platform / SRE Engineer"])
    GE["Gemini Enterprise Web App\n(Google Identity SSO & Governance)"]

    User -->|"HTTPS Chat + End-User Identity"| GE

    %% Root Orchestrator on Vertex AI Agent Runtime
    subgraph RootRuntime["Vertex AI Agent Runtime (Managed Reasoning Engine)"]
        direction TB
        RootCard["A2A Endpoint & Agent Card\n(/a2a/app/.well-known/agent-card.json)"]
        
        subgraph ADKWorkflow["code_assistant (ADK 2.0 Graph Workflow — gemini-3.5-flash)"]
            direction TB
            QE["1. query_extractor\n(Distills stack traces & artifacts)"]
            MS["2e. manual_search_agent\n(Local LlmAgent Node)"]
            Join["3. merge\n(JoinNode Synchronization Barrier)"]
            Synth["4. code_assist_synthesizer\n(Prioritized, Source-Cited Answer)"]
        end
        
        RootCard --> QE
        QE --> MS
        MS --> Join
        Join --> Synth
    end

    GE -->|"ADK / A2A Stream\n(Forwards user_id)"| RootCard

    %% Local Knowledge Integrations for Root Agent
    subgraph GCPKnowledge["Managed Knowledge & Skill Services (GCP)"]
        VAIS[("Vertex AI Search Datastore\n(code-manuals-datastore)")]
        GCSManuals[("Cloud Storage\n(Internal Engineering Runbooks)")]
        SkillReg["GCP Skill Registry\n(using-developer-knowledge-mcp)"]
        DevKnowMCP["Google Developer Knowledge MCP\n(developerknowledge.googleapis.com)"]
    end

    GCSManuals -.->|"Incremental Import"| VAIS
    MS -->|"gRPC / REST Search\n(ADC: discoveryengine.viewer)"| VAIS
    MS -->|"REST Skill Lookup\n(ADC: aiplatform.user)"| SkillReg
    MS -->|"Streamable HTTP MCP\n(OAuth2 Bearer + Quota Header)"| DevKnowMCP

    %% Specialist 1: GitHub Agent on Agent Runtime
    subgraph GitHubRuntime["Vertex AI Agent Runtime"]
        GHAgent["2a. github_agent\n(ADK Agent + McpToolset)"]
    end
    GitHubMCP["Hosted GitHub MCP Server\n(api.githubcopilot.com/mcp)"]

    QE -->|"A2A JSON-RPC + ADK Ext\n(OAuth2 ADC Bearer: aiplatform.user)"| GHAgent
    GHAgent -->|"Streamable HTTP MCP\n(Bearer: GITHUB_TOKEN, Read-Only Filter)"| GitHubMCP
    GHAgent -.->|"after_agent_callback\n(state['github_findings'])"| Join

    %% Specialist 2: Stack Exchange Agent on Cloud Run
    subgraph CloudRunSE["Cloud Run (Public Service)"]
        SEAgent["2b. stackexchange_agent\n(LangGraph + a2a-sdk 1.x Starlette)"]
    end
    SEAPI["Stack Exchange REST API\n(StackAPI)"]

    QE -->|"Standard A2A JSON-RPC (v0.3 Compat)\n(HTTPS Public)"| SEAgent
    SEAgent -->|"HTTPS REST"| SEAPI
    SEAgent -.->|"after_agent_callback\n(state['stackexchange_findings'])"| Join

    %% Specialist 3: Bug DB Agent on GKE
    subgraph GKERuntime["GKE Autopilot Cluster (Public LoadBalancer :8080)"]
        BQAgent["2c. bq_agent\n(ADK Agent + Workload Identity: bq-agent-app)"]
    end
    subgraph GCPData["Vertex AI & BigQuery (us-central1)"]
        Embed["Vertex AI Embeddings API\n(text-embedding-004, 768-dim)"]
        BQTable[("BigQuery Table\n(code_assist_bugs.known_bugs)")]
    end

    QE -->|"A2A JSON-RPC + ADK Ext\n(HTTP External LoadBalancer)"| BQAgent
    BQAgent -->|"gRPC / REST Embed\n(Workload Identity ADC)"| Embed
    BQAgent -->|"BigQuery SQL API\n(VECTOR_SEARCH COSINE)"| BQTable
    BQAgent -.->|"after_agent_callback\n(state['bug_findings'])"| Join

    %% Specialist 4: Salesforce Agent on Cloud Run + Memory Bank
    subgraph CloudRunSF["Cloud Run (Public Service)"]
        SFAgent["2d. salesforce_agent\n(ADK Agent + PreloadMemoryTool)"]
    end
    SFOrg["Salesforce Files Org\n(External Client App)"]
    MemBank[("Vertex AI Memory Bank\n(Scoped per End-User ID)")]

    QE -->|"A2A JSON-RPC + ADK Ext\n(Metadata: {'user_id': ctx.user_id})"| SFAgent
    SFAgent -->|"HTTPS REST / SOSL\n(2-Legged OAuth Client Credentials)"| SFOrg
    SFAgent <-->|"Read: PreloadMemoryTool\nWrite: add_session_to_memory()"| MemBank
    SFAgent -.->|"after_agent_callback\n(state['salesforce_findings'])"| Join
```

### Cross-Runtime A2A Protocol & Security Matrix

Every specialist exposes a standard A2A Agent Card (`/.well-known/agent-card.json` or `/a2a/app/.well-known/agent-card.json`) and a JSON-RPC message endpoint, decoupling the root orchestrator from each specialist's framework and compute platform:

| Component | Framework | Hosting Runtime | A2A Dialect | Caller Authentication & Authorization |
| :--- | :--- | :--- | :--- | :--- |
| **`code_assistant` (Root)** | ADK 2.0 `Workflow` | Vertex AI Agent Runtime | ADK A2A Extension | Google Identity via Gemini Enterprise + IAM |
| **`github_agent`** | ADK + `McpToolset` | Vertex AI Agent Runtime | ADK A2A (`use_legacy=False`) | OAuth2 Access Token via `GoogleADCAuth` + `roles/aiplatform.user` |
| **`stackexchange_agent`** | LangGraph + `a2a-sdk` 1.x | Cloud Run | Standard A2A (`v0.3` + `v1.0` dual card) | Public HTTPS (`--allow-unauthenticated`) |
| **`bq_agent`** | ADK + `google-cloud-bigquery` | GKE Autopilot | ADK A2A (`use_legacy=False`) | Public Kubernetes `LoadBalancer` (`:8080`); backend uses GKE Workload Identity |
| **`salesforce_agent`** | ADK + `VertexAiMemoryBankService` | Cloud Run | ADK A2A (`use_legacy=False`) + `user_id` metadata | Public HTTPS (`allUsers` `roles/run.invoker`); backend uses 2LO OAuth + ADC |
| **`manual_search_agent`** | ADK `LlmAgent` (In-Process) | Vertex AI Agent Runtime | Local Graph Node | Runtime Service Agent ADC (`roles/discoveryengine.viewer`, `roles/aiplatform.user`) |

---

## Repository Structure

```text
.
├── code-assistant/        # Root ADK 2.0 Workflow orchestrator, ADC auth client, state callbacks & Skill Registry publisher
├── github-agent/          # ADK specialist connecting to the remote GitHub MCP server (deployed to Agent Runtime)
├── stackexchange-agent/   # Deterministic LangGraph specialist served via custom a2a-sdk 1.x Starlette app (Cloud Run)
├── bq-agent/              # Spec-generated ADK specialist running BigQuery VECTOR_SEARCH + GKE Terraform manifests
├── salesforce-agent/      # ADK specialist querying Salesforce Files (2LO SOSL/REST) with Vertex AI Memory Bank (Cloud Run)
├── .gitignore             # Strict exclusion rules for secrets, .env files, Terraform state, and build artifacts
└── README.md              # Architecture & end-to-end implementation documentation
```

---

## Tech Stack & Services

| Technology / Service | Category | Role in Architecture |
| :--- | :--- | :--- |
| **Google Agent Development Kit (ADK 2.0)** | Agent Framework | Powers the declarative root `Workflow` graph (`JoinNode` fan-out/fan-in), `RemoteA2aAgent` clients, and ADK specialists. |
| **Agent2Agent (A2A) Protocol (`a2a-sdk`)** | Interop Protocol | Standardized HTTP + JSON-RPC contract and Agent Card discovery across ADK and non-ADK agents. |
| **Model Context Protocol (MCP)** | Tool Protocol | Connects agents to remote tool servers (`GitHub Copilot MCP` and `Google Developer Knowledge MCP`) over Streamable HTTP. |
| **LangGraph & Starlette** | Agent Framework | Implements a deterministic, zero-LLM Stack Exchange search graph wrapped in a dual-version (`0.3`/`1.0`) A2A ASGI server. |
| **Gemini 3.5 Flash (`gemini-3.5-flash`)** | Foundation Model | Default reasoning, query extraction, tool orchestration, and multi-source synthesis model via Vertex AI. |
| **Vertex AI Agent Runtime** | Managed Compute | Serverless managed runtime hosting `github_agent` and the root `code_assistant` Reasoning Engines. |
| **Google Cloud Run** | Serverless Containers | Hosts containerized HTTP A2A servers (`stackexchange_agent` and `salesforce_agent`) with scale-to-zero. |
| **Google Kubernetes Engine (GKE Autopilot)** | Container Orchestration | Hosts `bq_agent` behind an external `LoadBalancer` with GKE Workload Identity federation. |
| **BigQuery + Vertex AI Embeddings** | Vector Database | Stores historical incident embeddings (`text-embedding-004`, 768-dim) and executes cosine `VECTOR_SEARCH`. |
| **Vertex AI Search (Discovery Engine)** | Enterprise RAG | Indexes internal engineering handbooks and runbooks stored in Cloud Storage (`code-manuals-datastore`). |
| **GCP Skill Registry** | Dynamic Instructions | Stores on-demand operational skills (`using-developer-knowledge-mcp`) discovered at runtime via `SkillToolset`. |
| **Vertex AI Memory Bank** | Long-Term Memory | Extracts, deduplicates, and recalls durable per-user facts across separate chat sessions for `salesforce_agent`. |
| **Gemini Enterprise** | User Portal & Governance | Enterprise chat UI, Google Identity SSO integration, and user-level access control for the published system. |
| **`google-agents-cli` (`agents-cli`) & `uv`** | Developer Tooling | Scaffolds, evaluates, packages, deploys, and publishes agents across Agent Runtime, Cloud Run, GKE, and Gemini Enterprise. |
| **Terraform** | Infrastructure as Code | Provisions the GKE Autopilot cluster, Artifact Registry, Kubernetes resources, and Workload Identity IAM bindings. |

---

## Prerequisites

### 1. Required CLI Tools
- **Google Cloud SDK (`gcloud`)** authenticated with an active billing-enabled project
- **Python 3.11+** and **[`uv`](https://docs.astral.sh/uv/)** package/tool manager
- **`google-agents-cli`** (`uv tool install google-agents-cli`)
- **Terraform >= 1.5** (for GKE Autopilot infrastructure provisioning)
- **`kubectl`** and `gke-gcloud-auth-plugin` (for GKE inspection/verification)

### 2. Required Google Cloud APIs
Enable the following APIs in `<YOUR_PROJECT_ID>`:
- `aiplatform.googleapis.com` (Vertex AI, Agent Runtime, Embeddings, Memory Bank, Skill Registry)
- `discoveryengine.googleapis.com` (Vertex AI Search & Gemini Enterprise)
- `developerknowledge.googleapis.com` (Google Developer Knowledge MCP)
- `run.googleapis.com`, `cloudbuild.googleapis.com`, `artifactregistry.googleapis.com`
- `container.googleapis.com`, `compute.googleapis.com` (GKE Autopilot & LoadBalancer)
- `bigquery.googleapis.com` (BigQuery Vector Search)

### 3. Required IAM Roles
- **Developer / Deployment Identity:** `roles/owner` or a combination of `roles/aiplatform.admin`, `roles/discoveryengine.admin`, `roles/run.admin`, `roles/container.admin`, `roles/cloudbuild.builds.editor`, `roles/artifactregistry.admin`, `roles/bigquery.admin`, and `roles/resourcemanager.projectIamAdmin`.
- **Reasoning Engine Runtime Service Agent (`service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`):**
  - `roles/aiplatform.user` (invokes remote Agent Runtime engines and reads GCP Skill Registry)
  - `roles/discoveryengine.viewer` (queries the Vertex AI Search datastore)
- **GKE Workload Identity Service Account (`bq-agent-app@<YOUR_PROJECT_ID>.iam.gserviceaccount.com`):**
  - `roles/bigquery.jobUser` and `roles/bigquery.dataViewer` (runs `VECTOR_SEARCH` queries)
  - `roles/aiplatform.user` (generates `text-embedding-004` query embeddings and calls Gemini)

### 4. External Integrations & Environment Variables
| Variable | Used By | Description |
| :--- | :--- | :--- |
| `GOOGLE_CLOUD_PROJECT` | All Agents | Target GCP Project ID (`<YOUR_PROJECT_ID>`) |
| `GOOGLE_CLOUD_LOCATION` | ADK Agents | Vertex AI Gemini endpoint location (`global`) |
| `MODEL` | ADK Agents | Model identifier (`gemini-3.5-flash`) |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | `github-agent` | Classic GitHub PAT (`<GITHUB_TOKEN>`) with read-only `repo` and `read:org` scopes |
| `SALESFORCE_DOMAIN` | `salesforce-agent` | Salesforce My Domain host (e.g., `<YOUR_DOMAIN>.develop.my.salesforce.com`, no `https://`) |
| `SALESFORCE_CLIENT_ID` | `salesforce-agent` | Salesforce External Client App Consumer Key (`<SALESFORCE_CLIENT_ID>`) |
| `SALESFORCE_CLIENT_SECRET` | `salesforce-agent` | Salesforce External Client App Consumer Secret (`<SALESFORCE_CLIENT_SECRET>`) |
| `MEMORY_BANK_ID` | `salesforce-agent` | Provisioned Vertex AI Memory Bank Engine ID (`<MEMORY_BANK_ID>`) |
| `GITHUB_AGENT_URL`, `STACKEXCHANGE_AGENT_URL`, `BQ_AGENT_URL`, `SALESFORCE_AGENT_URL` | `code-assistant` | Reachable A2A Agent Card URLs (`.../.well-known/agent-card.json`) of all remote specialists |

---

## Step-by-Step Implementation Guide

### Phase 1: Environment Setup & Vertex AI Search Datastore

Authenticate both the `gcloud` CLI and Application Default Credentials (ADC), install `agents-cli`, and provision the **Vertex AI Search** datastore (`code-manuals-datastore`) backed by engineering runbooks in Cloud Storage.

```bash
export PROJECT_ID="<YOUR_PROJECT_ID>"
export REGION="us-central1"

gcloud auth login
gcloud config set project "${PROJECT_ID}"
gcloud auth application-default login

# Install google-agents-cli
export PATH="${HOME}/.local/bin:${PATH}"
uv tool install google-agents-cli
agents-cli info
```

Create the `code-manuals-datastore` search datastore and trigger an incremental GCS document import:

```bash
# 1. Create the Vertex AI Search datastore
curl -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/global/collections/default_collection/dataStores?dataStoreId=code-manuals-datastore" \
  -d '{
    "displayName": "Code manuals",
    "industryVertical": "GENERIC",
    "solutionTypes": ["SOLUTION_TYPE_SEARCH"],
    "contentConfig": "CONTENT_REQUIRED"
  }'

# 2. Import internal engineering manuals from Cloud Storage
curl -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  "https://discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/global/collections/default_collection/dataStores/code-manuals-datastore/branches/0/documents:import" \
  -d '{
    "reconciliationMode": "INCREMENTAL",
    "gcsSource": {
      "inputUris": ["gs://'"${PROJECT_ID}"'-bucket/code_manuals/*"],
      "dataSchema": "content"
    }
  }'
```

**Verification:** Confirm the import long-running operation JSON returns an `operations/...` resource name without `403` or `404` errors (if the datastore is still initializing, wait 10 seconds and retry the import).

---

### Phase 2: Deploy the GitHub Specialist Agent (ADK + Remote MCP on Agent Runtime)

The `github-agent` connects to GitHub's hosted MCP server (`https://api.githubcopilot.com/mcp/`) via ADK's `McpToolset` using `StreamableHTTPConnectionParams` and restricts exposed tools to read-only operations via `tool_filter`.

#### Key Implementation (`github-agent/app/agent.py`)
```python
GITHUB_TOOL_FILTER = ["search_repositories", "search_issues", "list_issues"]

github_mcp_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url=GITHUB_MCP_URL,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
        },
    ),
    tool_filter=GITHUB_TOOL_FILTER,
)

root_agent = Agent(
    name="github_agent",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    description=(
        "Specialized assistant for GitHub: searches repositories, issues, and "
        "pull requests via the GitHub MCP server."
    ),
    instruction=(
        "You are a specialized assistant for interacting with GitHub. "
        "Use the provided tools to search for repositories, find issues, and "
        "retrieve pull-request information, then answer with what you find. "
        "Be concise and cite the repository names / issue numbers you used."
    ),
    tools=[github_mcp_toolset],
)
```

#### Configure & Deploy to Vertex AI Agent Runtime
```bash
cd github-agent

cat << EOF > .env
GOOGLE_CLOUD_PROJECT=<YOUR_PROJECT_ID>
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=True
MODEL=gemini-3.5-flash
GITHUB_PERSONAL_ACCESS_TOKEN=<GITHUB_TOKEN>
GITHUB_MCP_URL=https://api.githubcopilot.com/mcp/
EOF

agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

# Poll deployment status until READY (approx. 5–10 minutes)
agents-cli deploy --status
```

#### Verification
```bash
export GITHUB_AGENT_URL="<GITHUB_AGENT_CARD_URL>"

# 1. Inspect the authenticated A2A Agent Card
curl -sS -H "Authorization: Bearer $(gcloud auth print-access-token)" "${GITHUB_AGENT_URL}" | python3 -m json.tool

# 2. Run an end-to-end query against the deployed Reasoning Engine
export GITHUB_ENGINE_URL=$(echo "${GITHUB_AGENT_URL}" | sed -E 's#/reasoningEngines/v1/#/v1/#; s#/api/.*##')
agents-cli run --url "${GITHUB_ENGINE_URL}" --mode adk "Find the google/adk-python repository"
```

---

### Phase 3: Deploy a Non-ADK LangGraph Specialist over A2A (Cloud Run)

To prove framework-agnostic interoperability, `stackexchange-agent` uses a deterministic **LangGraph** `StateGraph` (no LLM required) wrapped in a Starlette ASGI server built on `a2a-sdk` 1.x. Because ADK's `RemoteA2aAgent` currently uses an A2A `0.3` client parser, the server advertises **both** `1.0` and `0.3` interfaces and enables `enable_v0_3_compat=True`.

#### Key Implementation (`stackexchange-agent/app/agent.py` & `app/server.py`)
```python
# stackexchange-agent/app/agent.py
graph = (
    StateGraph(State)
    .add_node("search", search)
    .add_edge(START, "search")
    .add_edge("search", END)
    .compile()
)
```

```python
# stackexchange-agent/app/server.py
supported_interfaces=[
    AgentInterface(
        url=rpc_url,
        protocol_binding="JSONRPC",
        protocol_version="1.0",
    ),
    AgentInterface(
        url=rpc_url,
        protocol_binding="JSONRPC",
        protocol_version="0.3",
    ),
]
# ...
jsonrpc_routes = create_jsonrpc_routes(
    request_handler=request_handler,
    rpc_url=RPC_PATH,
    enable_v0_3_compat=True,
)
```

#### Build Container & Deploy to Cloud Run
```bash
cd ../stackexchange-agent

# Build and push image to Artifact Registry
gcloud builds submit --tag "${REGION}-docker.pkg.dev/${PROJECT_ID}/agents/stackexchange-agent:latest"

# Deploy public Cloud Run service
gcloud run deploy stackexchange-agent \
  --image "${REGION}-docker.pkg.dev/${PROJECT_ID}/agents/stackexchange-agent:latest" \
  --region "${REGION}" \
  --allow-unauthenticated \
  --port 8080

# Configure PUBLIC_URL so the Agent Card advertises its external HTTPS endpoint
export SE_URL=$(gcloud run services describe stackexchange-agent --region "${REGION}" --format='value(status.url)')
gcloud run services update stackexchange-agent --region "${REGION}" --set-env-vars "PUBLIC_URL=${SE_URL}"
```

#### Verification
```bash
export STACKEXCHANGE_AGENT_URL="${SE_URL}/.well-known/agent-card.json"
curl -sS "${STACKEXCHANGE_AGENT_URL}" | python3 -m json.tool
```
Confirm the JSON output includes `"skills"` (`search_stackexchange`), top-level `0.3` compatibility fields (`url`, `preferredTransport`), and both `1.0` and `0.3` entries in `supportedInterfaces`.

---

### Phase 4: Deploy the BigQuery Semantic Bug DB Specialist to GKE Autopilot

`bq-agent` performs read-only semantic search over historical engineering incidents stored in BigQuery (`code_assist_bugs.known_bugs` in `us-central1`). Queries are embedded with `text-embedding-004` (768 dimensions) to match the pre-computed `description_embedding` vector space, then matched via BigQuery `VECTOR_SEARCH` using cosine distance.

#### Key Implementation (`bq-agent/app/tools.py`)
```python
sql = f"""
SELECT
  base.bug_id AS bug_id,
  base.title AS title,
  base.description AS description,
  base.resolution AS resolution,
  distance
FROM VECTOR_SEARCH(
  TABLE `{project_id}.{dataset}.{table}`,
  'description_embedding',
  (SELECT @query_embedding AS embedding),
  query_column_to_search => 'embedding',
  top_k => 3,
  distance_type => 'COSINE'
)
ORDER BY distance ASC
"""

job_config = bigquery.QueryJobConfig(
    query_parameters=[
        bigquery.ArrayQueryParameter("query_embedding", "FLOAT64", query_vector)
    ]
)
```

#### Provision GKE Autopilot & Deploy via `agents-cli`
```bash
# Install agents-cli skills and ensure Terraform is available
agents-cli setup --agent all
terraform -version

cd ../bq-agent
agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project

# Ensure the Workload Identity GCP Service Account has BigQuery read/job permissions
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:bq-agent-app@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/bigquery.jobUser"

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:bq-agent-app@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/bigquery.dataViewer"
```

#### Verification
```bash
export BQ_AGENT_URL="http://<EXTERNAL_IP>:8080/a2a/app/.well-known/agent-card.json"
curl -sS "${BQ_AGENT_URL}" | python3 -m json.tool

BQ_BASE_URL="http://<EXTERNAL_IP>:8080"
agents-cli run --url "${BQ_BASE_URL}" --mode a2a "Have we seen a memory leak in a background worker before?"
```
Confirm the agent returns a grounded incident summary citing the matching `BUG-XXXX` ID and its concrete resolution.

---

### Phase 5: Orchestrate Specialists in an ADK 2.0 Graph Workflow

The root `code-assistant` orchestrates all specialists concurrently using ADK 2.0's `Workflow` and `JoinNode`:

1. **`capture_response_to_state` (`app/callbacks.py`):** Because `RemoteA2aAgent` emits session content events rather than setting an `LlmAgent` `output_key`, an `after_agent_callback` extracts each remote specialist's final text response and writes it into shared session state (`state[state_key]`).
2. **`GoogleADCAuth` (`app/auth.py`):** An `httpx.Auth` flow that calls `self._creds.before_request(...)` to attach and auto-refresh Google OAuth2 bearer tokens from ADC (resolving to user credentials locally and the Reasoning Engine Service Agent in production).
3. **`Workflow` + `JoinNode` (`app/agent.py`):** Connects `START -> query_extractor`, fans out to all 5 branches in parallel, synchronizes at `merge = JoinNode(name="merge")`, and passes the aggregated state keys into `code_assist_synthesizer`.

#### Key Implementation (`code-assistant/app/callbacks.py`, `app/auth.py`, `app/agent.py`)
```python
# code-assistant/app/callbacks.py
async def _after_agent_callback(callback_context: CallbackContext):
    name = callback_context.agent_name
    events = callback_context.session.events if callback_context.session else []
    for event in reversed(events):
        if event.author != name or not event.content or not event.content.parts:
            continue
        text_parts = [part.text for part in event.content.parts if part.text]
        if text_parts:
            callback_context.state[state_key] = "\n".join(text_parts)
            break
    return None
```

```python
# code-assistant/app/auth.py
class GoogleADCAuth(httpx.Auth):
    def __init__(self, scopes=("https://www.googleapis.com/auth/cloud-platform",)) -> None:
        self._creds, _ = google.auth.default(scopes=list(scopes))
        self._req = Request()

    def _apply(self, request: httpx.Request) -> None:
        self._creds.before_request(
            self._req,
            request.method,
            str(request.url),
            request.headers,
        )
```

```python
# code-assistant/app/agent.py
root_agent = Workflow(
    name="code_assist_agent",
    description=(
        "Researches an error across GitHub, Stack Exchange, Salesforce, and a bug "
        "database (all over A2A) plus code manuals in parallel, then blends a "
        "cited answer."
    ),
    edges=[
        ("START", query_extractor),
        (query_extractor, github_agent, merge),
        (query_extractor, stackexchange_agent, merge),
        (query_extractor, salesforce_agent, merge),
        (query_extractor, bug_db_agent, merge),
        (query_extractor, manual_search_agent, merge),
        (merge, synthesizer),
    ],
)
```

#### Configure Root Environment, Publish Skill & Test Locally
```bash
cd ../code-assistant

cat << EOF > .env
GOOGLE_CLOUD_PROJECT=<YOUR_PROJECT_ID>
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=True
MODEL=gemini-3.5-flash
DATASTORE_ID=code-manuals-datastore
DEVELOPER_KNOWLEDGE_MCP_URL=https://developerknowledge.googleapis.com/mcp
SKILL_REGISTRY_LOCATION=us-central1
GITHUB_AGENT_URL=${GITHUB_AGENT_URL}
STACKEXCHANGE_AGENT_URL=${STACKEXCHANGE_AGENT_URL}
SALESFORCE_AGENT_URL=added-in-phase-7
BQ_AGENT_URL=${BQ_AGENT_URL}
EOF

# Publish the Developer Knowledge MCP guidance skill to the regional Skill Registry
uv run python scripts/publish_skill.py \
  --project "${PROJECT_ID}" \
  --location us-central1

# Install dependencies and launch the local interactive playground
agents-cli install
agents-cli playground
```

**Verification:** In the local ADK Playground, ask: *"Our FastAPI service throws a 500 on startup after a dependency bump. What's the fix?"* Confirm all parallel nodes execute, `merge` waits for every branch, and `code_assist_synthesizer` produces a unified response citing the Bug Database, Engineering Handbook, GitHub, and Stack Exchange.

---

### Phase 6: Deploy Root Orchestrator, Grant Runtime IAM & Publish to Gemini Enterprise

Deploy `code-assistant` to Vertex AI Agent Runtime, grant its Reasoning Engine Service Agent least-privilege IAM roles to invoke `github-agent` and query Vertex AI Search, and publish it into **Gemini Enterprise**.

```bash
cd ~/agents/code-assistant

# Remove local .venv so external Python symlinks do not break source archiving
rm -rf .venv

agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

agents-cli deploy --status
```

#### Authorize the Reasoning Engine Service Agent
```bash
gcloud beta services identity create --service=aiplatform.googleapis.com --project="${PROJECT_ID}"

export PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')

# Allow calling GitHub Agent on Agent Runtime + loading skills from Skill Registry
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"

# Allow querying the Vertex AI Search code-manuals-datastore
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/discoveryengine.viewer"
```

#### Register in Gemini Enterprise
1. In the Google Cloud Console, open **Gemini Enterprise** and create a `global` app with App ID `enterprise-app`.
2. Under **Settings > Authentication**, configure **Google Identity** for the `global` location.
3. Publish the deployed Reasoning Engine into the Gemini Enterprise catalog:

```bash
cd ~/agents/code-assistant
agents-cli publish gemini-enterprise \
  --gemini-enterprise-app-id "projects/${PROJECT_NUMBER}/locations/global/collections/default_collection/engines/enterprise-app" \
  --display-name "Code Assist" \
  --description "Researches a production error across a bug database, the engineering handbook, Salesforce, GitHub, and Stack Exchange, and returns one cited fix."
```

**Verification:** Assign the **Agent User** role in Gemini Enterprise, open the web app integration link, and query *"A CloudSQL connection fails with 'too many connections' under load. Have we hit this incident before, what does the engineering handbook recommend, and what are the known fixes?"* Confirm a multi-source cited answer is returned.

---

### Phase 7: Extend the System with the Salesforce Specialist Agent (Cloud Run)

`salesforce-agent` searches organizational ADRs and policy documents hosted in **Salesforce Files** (`ContentVersion`) using 2-legged OAuth (`client_credentials`) and SOSL full-text search, downloading top-matching `.pdf`/`.docx`/`.md` files to extract contextual snippets.

#### Key Implementation (`salesforce-agent/app/salesforce_client.py`)
```python
def authenticate(self) -> dict:
    """Retrieves an app access token using the client-credentials (2LO) grant."""
    resp = requests.post(
        f"https://{self.domain}/services/oauth2/token",
        data={
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        },
        timeout=_TIMEOUT_SECONDS,
    )
    _raise_for_status(resp)
    return resp.json()
```

#### Deploy to Cloud Run & Rewire Root Orchestrator
```bash
cd ~/agents/salesforce-agent

cat << EOF > .env
GOOGLE_CLOUD_PROJECT=<YOUR_PROJECT_ID>
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=True
MODEL=gemini-3.5-flash
SALESFORCE_DOMAIN=<SALESFORCE_DOMAIN>
SALESFORCE_CLIENT_ID=<SALESFORCE_CLIENT_ID>
SALESFORCE_CLIENT_SECRET=<SALESFORCE_CLIENT_SECRET>
EOF

agents-cli deploy --project "${PROJECT_ID}" --region "${REGION}" --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

gcloud run services add-iam-policy-binding salesforce-agent \
  --region="${REGION}" --member="allUsers" --role="roles/run.invoker"

export SF_URL=$(gcloud run services describe salesforce-agent --region "${REGION}" --format='value(status.url)')
export SALESFORCE_AGENT_URL="${SF_URL}/a2a/app/.well-known/agent-card.json"
```

Update `SALESFORCE_AGENT_URL` in `~/agents/code-assistant/.env` and redeploy `code-assistant`.

**Verification:**
```bash
cd ~/agents/salesforce-agent
agents-cli run --url "${SF_URL}" --mode a2a "ADR-007"
```

---

### Phase 8: Enable Long-Term Per-User Memory with Vertex AI Memory Bank

By default, unauthenticated A2A requests carry no user identity, isolating state to ephemeral per-conversation IDs (`A2A_USER_{context_id}`). To persist durable user preferences across sessions:
1. **Root Metadata Forwarding (`code-assistant/app/app_utils/a2a.py`):** `user_id_meta_provider` injects `{"user_id": ctx.user_id}` into outgoing A2A request metadata.
2. **Specialist User Scoping (`salesforce-agent/app/app_utils/a2a.py`):** `_user_scoped_request_converter` extracts `request.metadata["user_id"]` and overrides `run_request.user_id`.
3. **Read & Write Hooks (`salesforce-agent/app/agent.py`):** `PreloadMemoryTool()` injects relevant user facts before each turn, while `generate_memories_callback` invokes `await callback_context.add_session_to_memory()` asynchronously after each turn.

#### Key Implementation (`salesforce-agent/app/app_utils/a2a.py` & `app/agent.py`)
```python
# salesforce-agent/app/app_utils/a2a.py
def _user_scoped_request_converter(
    request, part_converter=convert_a2a_part_to_genai_part
):
    run_request = convert_a2a_request_to_agent_run_request(
        request,
        part_converter=part_converter,
    )
    forwarded_user_id = (request.metadata or {}).get("user_id")
    if forwarded_user_id:
        run_request.user_id = forwarded_user_id
    return run_request
```

```python
# salesforce-agent/app/agent.py
async def generate_memories_callback(callback_context: CallbackContext) -> None:
    await callback_context.add_session_to_memory()

root_agent = Agent(
    name="salesforce_agent",
    # ...
    tools=[search_salesforce, PreloadMemoryTool()],
    after_agent_callback=generate_memories_callback,
)
```

#### Provision Memory Bank & Redeploy
```bash
cd ~/agents/salesforce-agent

GOOGLE_CLOUD_PROJECT="${PROJECT_ID}" \
MEMORY_BANK_LOCATION="us-central1" \
uv run python scripts/create_memory_bank.py

# Append the printed MEMORY_BANK_ID and regional location to .env
cat << EOF >> .env
MEMORY_BANK_ID=<MEMORY_BANK_ID>
MEMORY_BANK_LOCATION=us-central1
EOF

# Redeploy Salesforce agent and restore public Cloud Run invoker binding
agents-cli deploy --project "${PROJECT_ID}" --region "${REGION}" --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

gcloud run services add-iam-policy-binding salesforce-agent \
  --region="${REGION}" --member="allUsers" --role="roles/run.invoker"

# Redeploy root agent so user_id_meta_provider is active in Agent Runtime
cd ~/agents/code-assistant
rm -rf .venv
agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

**Verification:**
1. Open Gemini Enterprise and state a durable preference: *"I'm on the Payments team and I only care about Spanner documents."*
2. Wait ~60 seconds for asynchronous memory extraction/consolidation, then start a **new** conversation and ask for architecture policies without repeating your team or Spanner preference.
3. Confirm personalized recall in the response and inspect stored user-scoped facts in **Google Cloud Console > Agent Platform > Memory Bank**.

---

## Key Takeaways & Troubleshooting

### Architectural Takeaways
- **Agent Cards Decouple Teams & Runtimes:** Whether a specialist runs ADK on Agent Runtime, LangGraph on Cloud Run, or ADK on GKE Autopilot, the root orchestrator interacts with every peer identically via an HTTP Agent Card URL and JSON-RPC.
- **Explicit Synchronization (`JoinNode`) + State Callbacks:** In ADK 2.0 `Workflow` graphs, fanning in concurrent branches without a `JoinNode` triggers downstream synthesis prematurely once per branch. Pairing `JoinNode` with `after_agent_callback` bridges non-`LlmAgent` nodes (`RemoteA2aAgent`) cleanly into shared session state.
- **Identity Propagation Across Unauthenticated Boundaries:** When a user-facing orchestrator calls downstream specialists over A2A, forwarding `ctx.user_id` in A2A metadata allows downstream stateful services (like Vertex AI Memory Bank) to maintain per-user personalization across stateless HTTP hops.

### Common Pitfalls & Fixes
| Symptom / Error | Root Cause | Resolution |
| :--- | :--- | :--- |
| **Root ADK agent fails to parse `stackexchange-agent` card** | `a2a-sdk` 1.x moved endpoint metadata into `supportedInterfaces`, whereas ADK pins the `0.3` client schema. | Advertise **both** `1.0` and `0.3` `AgentInterface` objects on the `AgentCard` and set `enable_v0_3_compat=True` on `create_jsonrpc_routes`. |
| **`403 Permission Denied` calling `github-agent` or `code-manuals-datastore` after deploy (worked locally)** | Locally, `google.auth.default()` uses your user credentials; on Agent Runtime, it uses `service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`. | Provision the service identity (`gcloud beta services identity create --service=aiplatform.googleapis.com`) and grant `roles/aiplatform.user` and `roles/discoveryengine.viewer`. |
| **`service account info is missing 'email' field` during `agents-cli deploy`** | Python client libraries rely on Application Default Credentials (ADC), which expired or were never initialized separately from `gcloud auth login`. | Run `gcloud auth application-default login` and retry the deploy. |
| **Agent Runtime packaging fails on `.venv/bin/python` symlink** | Local testing (`agents-cli install` / `playground`) creates `.venv` with symlinks pointing outside the archive root. | Remove `.venv` (`rm -rf .venv`) before deploying or exclude `.venv/` via `.gitignore` / `.dockerignore`. |
| **`404 Not Found` on Skill Registry or Memory Bank calls** | Gemini models support the `global` endpoint (`GOOGLE_CLOUD_LOCATION=global`), but **Skill Registry** and **Vertex AI Memory Bank** are strictly regional services. | Pin `SKILL_REGISTRY_LOCATION=us-central1` and `MEMORY_BANK_LOCATION=us-central1` alongside `GOOGLE_CLOUD_LOCATION=global`. |
| **Cloud Run `403 Forbidden` after redeploying `salesforce-agent`** | `agents-cli deploy` reconciles Terraform/service configuration and resets unauthenticated invoker bindings. | Re-apply `gcloud run services add-iam-policy-binding salesforce-agent --region=${REGION} --member=allUsers --role=roles/run.invoker` after redeployment. |
| **GKE deploy fails initially with `Unauthorized` on `kubernetes_*` resources** | Freshly created GKE Autopilot cluster control-plane credentials have not yet propagated to the local kubeconfig context. | Re-run `agents-cli deploy` immediately; Terraform state retains the cluster and succeeds on the second pass. |
| **Meaningless or empty `VECTOR_SEARCH` matches in `bq-agent`** | Query embeddings were generated with a different model/dimension than stored table vectors, or `bq-agent-app` lacks BigQuery roles. | Always embed queries with `text-embedding-004` (768-dim) in `us-central1` and grant `roles/bigquery.jobUser` + `roles/bigquery.dataViewer` to `bq-agent-app@<YOUR_PROJECT_ID>.iam.gserviceaccount.com`. |
