# Code Assist Architecture and Implementation Guide

> Back to **[README.md](./README.md)** for the executive summary and high level diagrams.

This guide covers the component topology, A2A protocol design choices, external platform setup, Google Cloud prerequisites, all 8 build phases, key Python snippets, verification commands, and troubleshooting steps for **Code Assist**.

---

## Detailed Component Topology

```mermaid
%%{init: {'flowchart': {'curve': 'basis', 'nodeSpacing': 45, 'rankSpacing': 55}}}%%
flowchart TB
    %% ==================== ENTRYPOINT ====================
    User(["👩‍💻 Platform or SRE Engineer"])
    GE{{"✨ Gemini Enterprise Web App
    Google Identity SSO and Access Control"}}

    %% ==================== ROOT ORCHESTRATOR ====================
    subgraph RootRuntime["🧠 Vertex AI Agent Runtime (Root Reasoning Engine)"]
        direction TB
        RootCard(["🪪 Root A2A Endpoint and Agent Card
        /a2a/app/.well-known/agent-card.json"])

        subgraph ADKWorkflow["⚡ code_assistant: ADK 2.0 Graph Workflow (gemini-3.5-flash)"]
            direction TB
            QE[["🔍 1. query_extractor
            Pulls clean queries from stack traces"]]
            MS[["📘 2e. manual_search_agent
            Local ADK LlmAgent Node"]]
            Join{{"🔀 3. merge (JoinNode)
            Waits for all 5 parallel branches"}}
            Synth[["🎯 4. code_assist_synthesizer
            Combines findings with citations"]]
        end
    end

    %% ==================== SPECIALIST 2a: GITHUB ====================
    subgraph GitHubRuntime["🧠 Vertex AI Agent Runtime"]
        GHAgent[["🐙 2a. github_agent
        ADK Agent + McpToolset"]]
    end
    GitHubMCP("🔌 Hosted GitHub MCP Server
    api.githubcopilot.com/mcp")

    %% ==================== SPECIALIST 2b: STACK EXCHANGE ====================
    subgraph CloudRunSE["☁️ Cloud Run (LangGraph Service)"]
        SEAgent[["💬 2b. stackexchange_agent
        LangGraph + a2a-sdk 1.x Starlette"]]
    end
    SEAPI("🌐 Stack Exchange REST API
    StackAPI Questions and Answers")

    %% ==================== SPECIALIST 2c: BIGQUERY GKE ====================
    subgraph GKERuntime["☸️ GKE Autopilot (LoadBalancer :8080)"]
        BQAgent[["🐞 2c. bq_agent
        ADK Agent + Workload Identity"]]
    end
    subgraph GCPData["🗄️ Vertex AI and BigQuery Vector Search"]
        Embed("🧬 Vertex AI Embeddings API
        text-embedding-004 (768 dims)")
        BQTable[("📊 BigQuery Vector Table
        code_assist_bugs.known_bugs")]
    end

    %% ==================== SPECIALIST 2d: SALESFORCE + MEMORY ====================
    subgraph CloudRunSF["☁️ Cloud Run (Stateful Service)"]
        SFAgent[["🏢 2d. salesforce_agent
        ADK Agent + PreloadMemoryTool"]]
    end
    SFOrg("🔐 Salesforce Files Org
    External Client App (OAuth 2.0)")
    MemBank[("🧠 Vertex AI Memory Bank
    Remembers context per user")]

    %% ==================== LOCAL KNOWLEDGE & SKILLS (2e) ====================
    subgraph GCPKnowledge["📚 Managed Search, Skills and Cloud Docs"]
        GCSManuals[("🪣 Cloud Storage
        Internal Engineering Runbooks")]
        VAIS[("🔎 Vertex AI Search Datastore
        code-manuals-datastore")]
        SkillReg(["🧩 GCP Skill Registry
        using-developer-knowledge-mcp"])
        DevKnowMCP("🔌 Developer Knowledge MCP
        developerknowledge.googleapis.com")
    end

    %% ==================== DATA & PROTOCOL FLOWS ====================
    %% [0-2] Ingress and Workflow Entry
    User ==>|"HTTPS Chat + Google Identity"| GE
    GE ==>|"ADK / A2A Stream (user_id)"| RootCard
    RootCard ==> QE

    %% [3-7] Parallel Dispatch from query_extractor
    QE -->|"A2A + ADK Ext (OAuth2 ADC)"| GHAgent
    QE -->|"Standard A2A v0.3 JSON-RPC"| SEAgent
    QE -->|"A2A + ADK Ext (HTTP :8080)"| BQAgent
    QE -->|"A2A + ADK Ext (user_id metadata)"| SFAgent
    QE -->|"Local Graph Edge"| MS

    %% [8-17] Tool, MCP, Vector and Memory Integrations
    GHAgent -->|"Streamable HTTP MCP"| GitHubMCP
    SEAgent -->|"HTTPS REST"| SEAPI
    BQAgent -->|"Workload Identity ADC"| Embed
    BQAgent -->|"VECTOR_SEARCH (COSINE)"| BQTable
    SFAgent -->|"OAuth SOSL and REST"| SFOrg
    SFAgent <-->|"Read and save user context"| MemBank
    GCSManuals -.->|"Incremental Import"| VAIS
    MS -->|"Discovery Engine Search"| VAIS
    MS -->|"Load Skill Instructions"| SkillReg
    MS -->|"Streamable HTTP MCP"| DevKnowMCP

    %% [18-24] Synchronization, Synthesis and Response Stream
    GHAgent -.->|"state['github_findings']"| Join
    SEAgent -.->|"state['stackexchange_findings']"| Join
    BQAgent -.->|"state['bug_findings']"| Join
    SFAgent -.->|"state['salesforce_findings']"| Join
    MS -.->|"state['manual_findings']"| Join
    Join ==>|"All 5 branches complete"| Synth
    Synth ==>|"Streamed answer with citations"| GE

    %% ==================== NODE COLOR PALETTE ====================
    classDef userPortal fill:#4f46e5,stroke:#312e81,stroke-width:2.5px,color:#ffffff,font-weight:bold
    classDef rootNode fill:#1d4ed8,stroke:#1e3a8a,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef syncSynth fill:#d97706,stroke:#78350f,stroke-width:2.5px,color:#ffffff,font-weight:bold
    classDef adkSpec fill:#059669,stroke:#064e3b,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef polyglotSpec fill:#ea580c,stroke:#7c2d12,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef gcpStore fill:#7c3aed,stroke:#4c1d95,stroke-width:2px,color:#ffffff
    classDef mcpAndSaas fill:#0f766e,stroke:#134e4a,stroke-width:2px,color:#ffffff

    class User,GE userPortal
    class RootCard,QE,MS rootNode
    class Join,Synth syncSynth
    class GHAgent,BQAgent,SFAgent adkSpec
    class SEAgent polyglotSpec
    class GCSManuals,VAIS,SkillReg,Embed,BQTable,MemBank gcpStore
    class GitHubMCP,SEAPI,SFOrg,DevKnowMCP mcpAndSaas

    %% ==================== SUBGRAPH CONTAINER STYLING ====================
    style RootRuntime fill:#dbeafe,stroke:#1d4ed8,stroke-width:2.5px,color:#1e3a8a
    style ADKWorkflow fill:#eef2ff,stroke:#4338ca,stroke-width:2px,stroke-dasharray:6,color:#312e81
    style GitHubRuntime fill:#d1fae5,stroke:#059669,stroke-width:2px,color:#064e3b
    style CloudRunSE fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
    style GKERuntime fill:#cffafe,stroke:#0891b2,stroke-width:2px,color:#164e63
    style CloudRunSF fill:#ccfbf1,stroke:#0d9488,stroke-width:2px,color:#134e4a
    style GCPData fill:#f3e8ff,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    style GCPKnowledge fill:#ede9fe,stroke:#6d28d9,stroke-width:2px,color:#4c1d95

    %% ==================== COLORED PROTOCOL LINKS ====================
    %% Ingress (Indigo)
    linkStyle 0,1,2 stroke:#4f46e5,stroke-width:3px
    %% Parallel A2A and Local Dispatch (Electric Blue)
    linkStyle 3,4,5,6,7 stroke:#2563eb,stroke-width:2.5px
    %% External MCP and SaaS Calls (Teal)
    linkStyle 8,9,12,17 stroke:#0d9488,stroke-width:2px
    %% GCP Vector Search, Enterprise Search, Skills and Memory Bank (Violet)
    linkStyle 10,11,13,14,15,16 stroke:#7c3aed,stroke-width:2px
    %% Session State Collection, Synthesis and Response Stream (Amber Gold)
    linkStyle 18,19,20,21,22 stroke:#d97706,stroke-width:2px
    linkStyle 23,24 stroke:#b45309,stroke-width:3.5px
```

> **Color Guide**
> - 🟣 **Indigo (`User` and `Gemini Enterprise`)**: User login with Google Identity SSO and `user_id` forwarding.
> - 🔵 **Royal Blue (`Root Workflow` and Dispatch Arrows)**: ADK 2.0 `Workflow` orchestration and parallel calls to all five branches.
> - 🟢 **Emerald (`ADK Specialists`)** and 🟠 **Coral Orange (`LangGraph Specialist`)**: Specialist agents running on Vertex AI Agent Runtime, GKE Autopilot, and Cloud Run.
> - 🟣 **Violet (`GCP Data, Search and Memory`)** and 🩵 **Teal (`MCP and SaaS APIs`)**: BigQuery `VECTOR_SEARCH`, Vertex AI Search, Skill Registry, Memory Bank, remote MCP servers, and external REST APIs.
> - 🟡 **Amber Gold (`JoinNode` and `Synthesizer`)**: Synchronization barrier that collects session state from every branch before writing the final answer.

---

## Request Sequence Across Runtimes

```mermaid
sequenceDiagram
    autonumber
    actor Eng as 👩‍💻 Engineer
    participant GE as ✨ Gemini Enterprise
    participant QE as 🔍 query_extractor
    participant GH as 🐙 github_agent (Agent Runtime)
    participant SE as 💬 stackexchange_agent (Cloud Run)
    participant BQ as 🐞 bq_agent (GKE)
    participant SF as 🏢 salesforce_agent (Cloud Run)
    participant MS as 📘 manual_search_agent (Local)
    participant Join as 🔀 JoinNode + 🎯 Synthesizer

    rect rgba(79, 70, 229, 0.14)
        Note over Eng,QE: Stage 1: User Login and Query Extraction
        Eng->>GE: Paste production error or stack trace
        GE->>QE: Stream message with authenticated user_id
        QE->>QE: Pull clean search terms and error symbols
    end

    rect rgba(16, 185, 129, 0.14)
        Note over QE,MS: Stage 2: Parallel Research Across 5 Specialists
        par Branch 2a: GitHub Issues and PRs
            QE->>GH: A2A JSON-RPC (OAuth2 ADC Bearer)
            GH-->>Join: state["github_findings"] (MCP Search)
        and Branch 2b: Community Q&A (LangGraph)
            QE->>SE: Standard A2A v0.3 JSON-RPC
            SE-->>Join: state["stackexchange_findings"] (StackAPI)
        and Branch 2c: Historical Bug Vector DB
            QE->>BQ: A2A JSON-RPC (GKE LoadBalancer :8080)
            BQ-->>Join: state["bug_findings"] (BigQuery VECTOR_SEARCH)
        and Branch 2d: Architecture Docs and User Memory
            QE->>SF: A2A JSON-RPC + metadata.user_id
            SF-->>Join: state["salesforce_findings"] (SOSL + Memory Bank)
        and Branch 2e: Runbooks and Google Cloud Docs
            QE->>MS: Local ADK Graph Edge
            MS-->>Join: state["manual_findings"] (Vertex AI Search + Skill + MCP)
        end
    end

    rect rgba(245, 158, 11, 0.16)
        Note over Join,Eng: Stage 3: Synchronization and Final Answer
        Join->>Join: Wait for all 5 branches and combine findings
        Join-->>GE: Stream diagnosis with source citations
        GE-->>Eng: Show tailored fix in chat
    end
```

### A2A Protocol Design Choices

Every specialist is treated simply as an Agent Card at a URL, while five protocol dimensions govern how callers and servers connect:

| Dimension | What It Means | How Code Assist Uses It |
| :--- | :--- | :--- |
| **Agent Card** | JSON metadata at `/.well-known/agent-card.json` or `/a2a/app/.well-known/agent-card.json` listing skills and endpoints | Published by every remote specialist |
| **Transport** | `JSON-RPC` messages over HTTP | Used across all remote calls |
| **Standard vs ADK Extension** | ADK callers can opt into `use_legacy=False` for richer ADK event streaming when calling another ADK agent | Enabled for `github_agent`, `salesforce_agent`, and `bug_db_agent`; omitted for `stackexchange_agent` |
| **SDK Version (`1.x` vs `0.3`)** | `a2a-sdk` 1.x changed its card layout while ADK's client parser expects `0.3` | `stackexchange_agent` runs `a2a-sdk` 1.x and advertises both `1.0` and `0.3` interfaces |
| **Serving Style** | Custom `a2a-sdk` ASGI app vs scaffolded `agents-cli` ADK server | `stackexchange_agent` serves itself via Starlette; the other specialists use `agents-cli` |

---

## Prerequisites

### 1. CLI Tools
- **Google Cloud SDK (`gcloud`)** signed in to a project with billing enabled
- **Python 3.11+** and **[`uv`](https://docs.astral.sh/uv/)** for Python package and tool management
- **`google-agents-cli`** (`uv tool install google-agents-cli`)
- **Terraform >= 1.5** (provisions the GKE Autopilot cluster and resources for `bq-agent`)
- **`kubectl`** and `gke-gcloud-auth-plugin` (optional, for inspecting GKE workloads)

### 2. Google Cloud APIs
Enable these APIs in `<YOUR_PROJECT_ID>`:
- `aiplatform.googleapis.com` (Vertex AI, Agent Runtime, Embeddings, Memory Bank, Skill Registry)
- `discoveryengine.googleapis.com` (Vertex AI Search and Gemini Enterprise)
- `developerknowledge.googleapis.com` (Google Developer Knowledge MCP)
- `run.googleapis.com`, `cloudbuild.googleapis.com`, `artifactregistry.googleapis.com`
- `container.googleapis.com`, `compute.googleapis.com` (GKE Autopilot and LoadBalancer)
- `bigquery.googleapis.com` (BigQuery Vector Search)

### 3. IAM Roles
- **Your Developer Account:** `roles/owner`, or individual admin roles for Vertex AI (`roles/aiplatform.admin`), Discovery Engine (`roles/discoveryengine.admin`), Cloud Run (`roles/run.admin`), GKE (`roles/container.admin`), Cloud Build (`roles/cloudbuild.builds.editor`), Artifact Registry (`roles/artifactregistry.admin`), BigQuery (`roles/bigquery.admin`), and Project IAM (`roles/resourcemanager.projectIamAdmin`).
- **Reasoning Engine Service Agent (`service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`):**
  - `roles/aiplatform.user` (calls remote Reasoning Engines and reads from GCP Skill Registry)
  - `roles/discoveryengine.viewer` (searches `code-manuals-datastore` in Vertex AI Search)
- **GKE Workload Identity Service Account (`bq-agent-app@<YOUR_PROJECT_ID>.iam.gserviceaccount.com`):**
  - `roles/iam.workloadIdentityUser` (bound to the Kubernetes service account in GKE)
  - `roles/bigquery.jobUser` and `roles/bigquery.dataViewer` (executes `VECTOR_SEARCH` queries)
  - `roles/aiplatform.user` (generates `text-embedding-004` query embeddings and calls Gemini)

### 4. External Platform Accounts and Credentials
1. **GitHub Classic Personal Access Token:**
   - Generate a classic PAT under **GitHub > Settings > Developer settings > Personal access tokens (Tokens classic)** with `repo` and `read:org` scopes (`<GITHUB_TOKEN>`). Because `github-agent` filters tools to read operations only, read scopes are sufficient.
2. **Salesforce Developer Edition Org and External Client App:**
   - Sign up for a free **Salesforce Developer Edition** org and upload your organization's `.pdf`, `.docx`, or `.md` ADR and policy documents in **App Launcher > Files** (Salesforce indexes uploaded files in the background over a few minutes).
   - In **Setup > App Manager**, choose **New External Client App**:
     - Enable OAuth with Callback URL `https://login.salesforce.com/services/oauth2/callback`.
     - Add scopes **Manage user data via APIs (`api`)** and **Perform requests at any time (`refresh_token, offline_access`)**.
     - Check **Enable Client Credentials Flow** and create the app.
   - In **Setup > External Client App Manager**, open **Edit Policies** for the app:
     - Under **OAuth Policies**, check **Enable Client Credentials Flow** and set **Run As User** to your Salesforce username.
     - Set **IP Relaxation** to **Relax IP restrictions** so Cloud Run egress IPs are not blocked, then save.
   - Open the app's **Settings > OAuth Settings** tab and click **Consumer Key and Secret** to copy `<SALESFORCE_CLIENT_ID>` and `<SALESFORCE_CLIENT_SECRET>`.
   - In **Setup > My Domain**, copy the hostname from **Current My Domain URL** (for example `<YOUR_DOMAIN>.develop.my.salesforce.com`, without `https://` or trailing text) as `<SALESFORCE_DOMAIN>`.

### 5. Environment Variables Summary
| Variable | Used By | Purpose |
| :--- | :--- | :--- |
| `GOOGLE_CLOUD_PROJECT` | All Agents | Your Google Cloud Project ID (`<YOUR_PROJECT_ID>`) |
| `GOOGLE_CLOUD_LOCATION` | ADK Agents | Vertex AI Gemini location (`global`) |
| `MODEL` | ADK Agents | Gemini model name (`gemini-3.5-flash`) |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | `github-agent` | Classic GitHub PAT (`<GITHUB_TOKEN>`) with `repo` and `read:org` scopes |
| `SALESFORCE_DOMAIN` | `salesforce-agent` | Salesforce My Domain hostname (`<YOUR_DOMAIN>.develop.my.salesforce.com`) |
| `SALESFORCE_CLIENT_ID` | `salesforce-agent` | Salesforce External Client App Consumer Key (`<SALESFORCE_CLIENT_ID>`) |
| `SALESFORCE_CLIENT_SECRET` | `salesforce-agent` | Salesforce External Client App Consumer Secret (`<SALESFORCE_CLIENT_SECRET>`) |
| `MEMORY_BANK_ID` | `salesforce-agent` | Vertex AI Memory Bank ID (`<MEMORY_BANK_ID>`) |
| `GITHUB_AGENT_URL`, `STACKEXCHANGE_AGENT_URL`, `BQ_AGENT_URL`, `SALESFORCE_AGENT_URL` | `code-assistant` | Full A2A Agent Card URLs (`.../.well-known/agent-card.json`) for the four remote specialists |

---

## Implementation Guide

### Phase 1: Set Up the Environment and Vertex AI Search

Sign in with both `gcloud` and Application Default Credentials (ADC). `gcloud auth login` authenticates the CLI, while Python SDKs used by `agents-cli` require ADC. Next, install `agents-cli` and create the **Vertex AI Search** datastore (`code-manuals-datastore`) backed by engineering runbooks in Cloud Storage.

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

Create `code-manuals-datastore` and trigger an incremental import from your Cloud Storage bucket:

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

**What to check:** The import call returns a JSON payload with an `operations/...` resource name. Because the datastore initializes in the background, if the import returns `403 PERMISSION_DENIED` right away, wait 10 seconds and run the import command once more.

---

### Phase 2: Deploy the GitHub Specialist to Vertex AI Agent Runtime

`github-agent` is an ADK agent that connects to GitHub's hosted MCP server (`https://api.githubcopilot.com/mcp/`) through `McpToolset`. Passing `tool_filter` narrows exposed tools to read operations only, improving safety, latency, and tool selection accuracy. Because `is_a2a: true` is set in `agents-cli-manifest.yaml`, Agent Runtime serves the A2A Agent Card and `JSON-RPC` endpoint automatically.

#### Core Code (`github-agent/app/agent.py`)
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

#### Configure and Deploy
```bash
cd ~/agents/github-agent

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

# Check deployment progress until the status reaches READY (usually 5 to 10 minutes)
agents-cli deploy --status
```

#### Verify It Works
Save the printed Agent Card URL to `~/.bashrc` and test both the card and live query execution (passing `--url` tests the deployed Reasoning Engine rather than local code):

```bash
export GITHUB_AGENT_URL="<GITHUB_AGENT_CARD_URL>"
echo "export GITHUB_AGENT_URL='${GITHUB_AGENT_URL}'" >> ~/.bashrc

# 1. Fetch the A2A Agent Card using an OAuth bearer token
curl -sS -H "Authorization: Bearer $(gcloud auth print-access-token)" "${GITHUB_AGENT_URL}" | python3 -m json.tool

# 2. Derive the Reasoning Engine URL and run a live query
export GITHUB_ENGINE_URL=$(echo "${GITHUB_AGENT_URL}" | sed -E 's#/reasoningEngines/v1/#/v1/#; s#/api/.*##')
agents-cli run --url "${GITHUB_ENGINE_URL}" --mode adk "Find the google/adk-python repository"
```

---

### Phase 3: Deploy the LangGraph Stack Exchange Agent to Cloud Run

To demonstrate that any framework can join an A2A system without being rewritten in ADK, `stackexchange-agent` uses a **LangGraph** `StateGraph` that runs a Stack Exchange API search directly without an LLM, wrapped in a Starlette server built on `a2a-sdk` 1.x.

Because ADK's `RemoteA2aAgent` currently uses an A2A `0.3` client parser while `a2a-sdk` 1.x defaults to the `1.0` schema, the server advertises both `1.0` and `0.3` in `supported_interfaces` and enables `enable_v0_3_compat=True`.

#### Core Code (`stackexchange-agent/app/agent.py` and `app/server.py`)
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

#### Build and Deploy to Cloud Run
```bash
cd ~/agents/stackexchange-agent

# Build the container image with Cloud Build
gcloud builds submit --tag "${REGION}-docker.pkg.dev/${PROJECT_ID}/agents/stackexchange-agent:latest"

# Deploy as a public Cloud Run service
gcloud run deploy stackexchange-agent \
  --image "${REGION}-docker.pkg.dev/${PROJECT_ID}/agents/stackexchange-agent:latest" \
  --region "${REGION}" \
  --allow-unauthenticated \
  --port 8080

# Set PUBLIC_URL so the Agent Card advertises the external HTTPS URL
export SE_URL=$(gcloud run services describe stackexchange-agent --region "${REGION}" --format='value(status.url)')
gcloud run services update stackexchange-agent --region "${REGION}" --set-env-vars "PUBLIC_URL=${SE_URL}"
```

#### Verify It Works
```bash
export STACKEXCHANGE_AGENT_URL="${SE_URL}/.well-known/agent-card.json"
echo "export STACKEXCHANGE_AGENT_URL='${STACKEXCHANGE_AGENT_URL}'" >> ~/.bashrc

curl -sS "${STACKEXCHANGE_AGENT_URL}" | python3 -m json.tool
```
Check that the JSON output lists the `search_stackexchange` skill, includes the `0.3` fields (`url` and `preferredTransport`), and shows both `1.0` and `0.3` under `supportedInterfaces`.

---

### Phase 4: Generate and Deploy the BigQuery Bug Search Agent on GKE Autopilot

`bq-agent` is generated from a structured specification using the Antigravity coding agent (`agy`) equipped with `agents-cli` skills, and deployed onto **GKE Autopilot**. It runs semantic search over a BigQuery table (`code_assist_bugs.known_bugs` in `us-central1`) with the following schema:

| Column | Type | Notes |
| :--- | :--- | :--- |
| `bug_id` | `STRING` | Stable incident ID cited in responses (for example `BUG-1001`) |
| `title` | `STRING` | Short incident title |
| `description` | `STRING` | Problem statement that was embedded |
| `resolution` | `STRING` | Concrete engineering fix |
| `description_embedding` | `ARRAY<FLOAT64>` | 768 dimensional vector generated with `text-embedding-004` |

Incoming queries must be embedded with the same `text-embedding-004` model (768 dimensions) in `us-central1` so query vectors live in the same vector space as stored rows.

#### Core Code (`bq-agent/app/tools.py`)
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

#### Install Tooling, Provision GKE Autopilot, and Deploy
```bash
# 1. Install agents-cli coding assistant skills
agents-cli setup --agent all

# 2. Install Terraform if not already present
wget -O - https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(grep -oP '(?<=UBUNTU_CODENAME=).*' /etc/os-release || lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install -y terraform
terraform -version

# 3. Deploy bq-agent to GKE Autopilot (provisions cluster and external LoadBalancer)
cd ~/agents/bq-agent
agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project

# 4. Grant BigQuery permissions to the GKE Workload Identity service account
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:bq-agent-app@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/bigquery.jobUser"

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:bq-agent-app@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/bigquery.dataViewer"
```

#### Verify It Works
```bash
export BQ_AGENT_URL="http://<EXTERNAL_IP>:8080/a2a/app/.well-known/agent-card.json"
echo "export BQ_AGENT_URL='${BQ_AGENT_URL}'" >> ~/.bashrc
curl -sS "${BQ_AGENT_URL}" | python3 -m json.tool

cd ~/agents/bq-agent
BQ_BASE_URL=$(echo "${BQ_AGENT_URL}" | sed -E 's#(://[^/]+).*#\1#')
agents-cli run --url "${BQ_BASE_URL}" --mode a2a "Have we seen a memory leak in a background worker before?"
```
Confirm the agent returns a matching `BUG-XXXX` record from BigQuery with its resolution, and never invents incidents when nothing matches.

---

### Phase 5: Orchestrate All Specialists in an ADK 2.0 Graph Workflow

The root `code-assistant` project coordinates all five research branches in parallel using ADK 2.0's `Workflow` and `JoinNode`:

1. **`capture_response_to_state` (`app/callbacks.py`):** `RemoteA2aAgent` emits session content events rather than setting an `LlmAgent` `output_key`. An `after_agent_callback` extracts each remote specialist's final text reply and saves it into `callback_context.state[state_key]`.
2. **`GoogleADCAuth` (`app/auth.py`):** Custom `httpx.Auth` handler that calls `self._creds.before_request(...)` to attach and refresh Google OAuth2 bearer tokens from Application Default Credentials (using your personal login locally and the Reasoning Engine service account when deployed).
3. **Specialist Nodes and `Workflow` (`app/agent.py`):** Wires ADK specialists with `RemoteA2aAgent(..., use_legacy=False)` and the LangGraph Stack Exchange service with `CleanQueryRemoteA2aAgent` (standard `0.3` mode), fans out from `query_extractor` to all five branches, synchronizes at `merge = JoinNode(name="merge")`, and passes the collected state into `code_assist_synthesizer`.

#### Core Code (`code-assistant/app/callbacks.py`, `app/auth.py`, `app/agent.py`)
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
github_agent = RemoteA2aAgent(
    name="github_agent",
    description="Searches GitHub repositories, issues, and pull requests for matching errors and fixes.",
    agent_card=GITHUB_AGENT_URL,
    httpx_client=google_authed_client(),
    use_legacy=False,
    after_agent_callback=capture_response_to_state("github_findings"),
)

stackexchange_agent = CleanQueryRemoteA2aAgent(
    name="stackexchange_agent",
    description="Searches Stack Exchange for programming questions, errors, and community solutions.",
    agent_card=STACKEXCHANGE_AGENT_URL,
    after_agent_callback=capture_response_to_state("stackexchange_findings"),
)

salesforce_agent = RemoteA2aAgent(
    name="salesforce_agent",
    description="Searches other teams' architecture decision records (ADRs) and org-wide engineering policies in the Salesforce document library.",
    agent_card=SALESFORCE_AGENT_URL,
    use_legacy=False,
    a2a_request_meta_provider=user_id_meta_provider,
    after_agent_callback=capture_response_to_state("salesforce_findings"),
)

bug_db_agent = RemoteA2aAgent(
    name="bug_db_agent",
    description="Searches the internal bug database in BigQuery.",
    agent_card=BQ_AGENT_URL,
    use_legacy=False,
    after_agent_callback=capture_response_to_state("bug_findings"),
)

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

#### Configure `.env`, Publish the Developer Knowledge Skill, and Test Locally
```bash
cd ~/agents/code-assistant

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

# Confirm none of the specialist URLs are empty
blank=$(grep -E '^(GITHUB_AGENT_URL|STACKEXCHANGE_AGENT_URL|BQ_AGENT_URL)=$' .env)
if [ -n "${blank}" ]; then
  echo "Missing specialist URLs:"
  echo "${blank}"
else
  echo "All specialist URLs are set."
fi

# Publish app/skills/using-developer-knowledge-mcp/SKILL.md to GCP Skill Registry
uv run python scripts/publish_skill.py \
  --project "${PROJECT_ID}" \
  --location us-central1

# Install dependencies and launch the local ADK Playground
agents-cli install
agents-cli playground
```

**What to check in the Playground:**
1. Ask *"Our FastAPI service throws a 500 on startup after a dependency bump. What's the fix?"* Confirm all parallel nodes run, pause at `merge`, and produce a combined answer citing the Bug Database, Engineering Handbook, GitHub, and Stack Exchange.
2. Ask a Google Cloud question such as *"Cloud Run deployment fails: the container failed to start and listen on the PORT"* and expand `manual_search_agent` in the execution trace to see it run `search_skills`, then `load_skill` (`using-developer-knowledge-mcp`), then the Developer Knowledge MCP tools to cite official Google docs.

---

### Phase 6: Deploy the Root Agent and Register in Gemini Enterprise

Deploy `code-assistant` to Vertex AI Agent Runtime, grant its runtime service account IAM access to invoke `github-agent` and query Vertex AI Search, and publish it to **Gemini Enterprise**.

```bash
cd ~/agents/code-assistant

# Remove local .venv first so external Python symlinks do not break source archiving
rm -rf .venv

agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

agents-cli deploy --status
```

#### Grant Runtime IAM Roles
```bash
gcloud beta services identity create --service=aiplatform.googleapis.com --project="${PROJECT_ID}"

export PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')

# Needed to invoke github-agent on Agent Runtime and load skills from Skill Registry
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"

# Needed to query code-manuals-datastore in Vertex AI Search
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/discoveryengine.viewer"
```

#### Verify in Agent Platform Console
1. In the Google Cloud Console, go to **Agent Platform > Agents > Scale > Deployments**, open `code-assistant`, and run *"A CloudSQL connection fails with too many connections under load. What's the fix?"* in the **Playground** tab.
2. Open **Agent Platform > Govern > Agent Registry** and confirm `code-assistant` is listed.

#### Create the Gemini Enterprise App and Publish
Create the Gemini Enterprise app in the Cloud Console UI rather than via the API so the backend completes initial provisioning and quota allocation:
1. Open **Gemini Enterprise** in the Google Cloud Console, click **Create app**, set both the name and App ID to `enterprise-app`, choose location `global`, and click **Create** (if the console appends a suffix to the App ID, use that exact ID in the publish command below).
2. Under **Settings > Authentication**, edit the `global` location, select **Google Identity**, and click **Save**.
3. Publish the deployed Reasoning Engine from `~/agents/code-assistant` (where `agents-cli` reads `deployment_metadata.json` automatically):

```bash
cd ~/agents/code-assistant
agents-cli publish gemini-enterprise \
  --gemini-enterprise-app-id "projects/${PROJECT_NUMBER}/locations/global/collections/default_collection/engines/enterprise-app" \
  --display-name "Code Assist" \
  --description "Researches a production error across a bug database, the engineering handbook, Salesforce, GitHub, and Stack Exchange, and returns one cited fix."
```

4. In the Gemini Enterprise console, open `enterprise-app` > **Agents** > **Code Assist** > **User permissions**, add your user (or **All users**) with the **Agent User** role, and save.
5. Open the web app link on the **Integration** tab, select **Code Assist**, and ask: *"A CloudSQL connection fails with 'too many connections' under load. Have we hit this incident before, what does the engineering handbook recommend, and what are the known fixes?"*

---

### Phase 7: Extend the Running System with the Salesforce Specialist (Cloud Run)

`salesforce-agent` searches organizational ADRs and engineering policies stored in **Salesforce Files** (`ContentVersion`) using the OAuth 2.0 `client_credentials` flow and SOSL search, downloading matching `.pdf`, `.docx`, or `.md` files to extract relevant passages.

#### Core Code (`salesforce-agent/app/salesforce_client.py`)
```python
def authenticate(self) -> dict:
    """Retrieves an app access token using the client_credentials grant."""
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

#### Deploy `salesforce-agent` to Cloud Run and Rewire `code-assistant`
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
echo "export SALESFORCE_AGENT_URL='${SALESFORCE_AGENT_URL}'" >> ~/.bashrc

# Test the standalone Salesforce specialist over A2A
curl -sS "${SALESFORCE_AGENT_URL}" | python3 -m json.tool
agents-cli run --url "${SF_URL}" --mode a2a "ADR-007"
```

Update `SALESFORCE_AGENT_URL` in `~/agents/code-assistant/.env` and redeploy the root workflow so it includes Salesforce findings:

```bash
cd ~/agents/code-assistant
sed -i "s|^SALESFORCE_AGENT_URL=.*|SALESFORCE_AGENT_URL=${SALESFORCE_AGENT_URL}|" .env
rm -rf .venv

agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

---

### Phase 8: Enable Persistent User Memory with Vertex AI Memory Bank

Without user identity propagation, each unauthenticated A2A request gets a temporary conversation ID (`A2A_USER_{context_id}`) and forgets the user as soon as a chat ends. **Vertex AI Memory Bank** separates short term session messages from durable user facts across conversations through four components:

1. **Forward `user_id` from Root (`code-assistant/app/app_utils/a2a.py`):** `user_id_meta_provider` injects `{"user_id": ctx.user_id}` into outgoing A2A metadata.
2. **Scope Incoming Requests to that User (`salesforce-agent/app/app_utils/a2a.py`):** `_user_scoped_request_converter` reads `request.metadata["user_id"]` and overrides `run_request.user_id`.
3. **Select Memory Service (`salesforce-agent/app/app_utils/services.py`):** `get_memory_service()` switches from `InMemoryMemoryService` to `VertexAiMemoryBankService` whenever `MEMORY_BANK_ID` is configured.
4. **Read and Save Facts (`salesforce-agent/app/agent.py` and `scripts/create_memory_bank.py`):** `PreloadMemoryTool()` loads stored facts before each turn, `generate_memories_callback` triggers asynchronous memory extraction after each turn, and `create_memory_bank.py` idempotently provisions the `salesforce-agent-memory` engine.

#### Core Code
```python
# code-assistant/app/app_utils/a2a.py
def user_id_meta_provider(ctx: InvocationContext, a2a_message) -> dict[str, str]:
    return {"user_id": ctx.user_id}
```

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

```python
# salesforce-agent/scripts/create_memory_bank.py
agent_engine = next(
    (
        engine
        for engine in client.agent_engines.list()
        if engine.api_resource.display_name == DISPLAY_NAME
    ),
    None,
)
if agent_engine is None:
    agent_engine = client.agent_engines.create(
        config={"display_name": DISPLAY_NAME}
    )
```

#### Provision Memory Bank and Redeploy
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

# Redeploy salesforce-agent and restore public Cloud Run invoker access
agents-cli deploy --project "${PROJECT_ID}" --region "${REGION}" --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

gcloud run services add-iam-policy-binding salesforce-agent \
  --region="${REGION}" --member="allUsers" --role="roles/run.invoker"

# Redeploy code-assistant so user_id_meta_provider is active in Agent Runtime
cd ~/agents/code-assistant
rm -rf .venv
agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

#### Verify Cross Conversation Recall and Console Entries
1. In **Gemini Enterprise**, start a chat and state a lasting fact about yourself: *"I'm on the Payments team and I only care about Spanner documents."* (Memory Bank extracts durable facts about the user rather than storing routine error questions, and deduplicates repeated statements asynchronously in the background.)
2. Wait about 60 seconds for background extraction, open a **new** conversation, and ask for architecture policies without repeating your team or Spanner preference.
3. Confirm the response recalls your preference, and inspect the extracted memory scoped to your email under **Google Cloud Console > Agent Platform > Agents > Memory Bank > `salesforce-agent-memory` > Memories**.

---

## Lessons Learned and Troubleshooting

### Practical Takeaways
- **Agent Cards Keep Services Loosely Coupled:** Whether a team builds with ADK on Agent Runtime, LangGraph on Cloud Run, or ADK on GKE, the root workflow integrates with every peer through one Agent Card URL and standard `JSON-RPC` calls.
- **Always Pair Parallel Branches with `JoinNode`:** In ADK 2.0 `Workflow` graphs, connecting parallel branches directly to a downstream agent triggers that downstream node five separate times. `JoinNode` acts as a synchronization barrier while `after_agent_callback` copies `RemoteA2aAgent` replies into shared session state.
- **Pass User Identity Explicitly Over A2A:** Forwarding `ctx.user_id` inside A2A metadata allows downstream services like `salesforce-agent` to scope Vertex AI Memory Bank entries to the real authenticated user across stateless HTTP hops.

### Common Issues and Fixes
| Symptom | Why It Happens | How to Fix It |
| :--- | :--- | :--- |
| **Root ADK agent fails to parse the `stackexchange-agent` card** | `a2a-sdk` 1.x puts endpoint details inside `supportedInterfaces`, while ADK's client parser reads `0.3` fields. | Include both `1.0` and `0.3` `AgentInterface` entries on `AgentCard` and pass `enable_v0_3_compat=True` to `create_jsonrpc_routes`. |
| **`403 Permission Denied` calling `github-agent` or `code-manuals-datastore` after deployment** | Locally, `google.auth.default()` uses your personal credentials. On Agent Runtime, it runs as `service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`. | Create the Vertex AI service identity (`gcloud beta services identity create --service=aiplatform.googleapis.com`) and grant it `roles/aiplatform.user` and `roles/discoveryengine.viewer`. |
| **`service account info is missing 'email' field` during `agents-cli deploy`** | Python SDKs use Application Default Credentials (ADC), which expire independently of `gcloud auth login`. | Run `gcloud auth application-default login` and run the deploy command again. |
| **Agent Runtime packaging fails on `.venv/bin/python`** | Running `agents-cli install` or `playground` creates a local `.venv` containing symlinks to Python binaries outside the project folder. | Delete `.venv` (`rm -rf .venv`) before running `agents-cli deploy`. |
| **`404 Not Found` when calling Skill Registry or Memory Bank** | Gemini models work on the `global` endpoint (`GOOGLE_CLOUD_LOCATION=global`), but Skill Registry and Memory Bank only exist in regional endpoints. | Set `SKILL_REGISTRY_LOCATION=us-central1` and `MEMORY_BANK_LOCATION=us-central1` alongside `GOOGLE_CLOUD_LOCATION=global`. |
| **Cloud Run returns `403 Forbidden` after redeploying `salesforce-agent`** | Running `agents-cli deploy` reapplies Terraform settings and removes manual `allUsers` IAM bindings. | Run `gcloud run services add-iam-policy-binding salesforce-agent --region=${REGION} --member=allUsers --role=roles/run.invoker` after each deploy. |
| **First GKE deploy fails with `Unauthorized` on Kubernetes resources** | Newly created GKE Autopilot cluster credentials can take a moment to settle in kubeconfig. | Run `agents-cli deploy` a second time; Terraform reuses the cluster from state and completes the Kubernetes resources. |
| **`VECTOR_SEARCH` in `bq-agent` returns empty or irrelevant bugs** | Query embeddings used a different model/dimension than stored table vectors, or `bq-agent-app` lacks BigQuery IAM roles or `roles/iam.workloadIdentityUser`. | Embed queries with `text-embedding-004` (768 dims) in `us-central1`, and verify `roles/bigquery.jobUser`, `roles/bigquery.dataViewer`, and Workload Identity binding on `bq-agent-app@<YOUR_PROJECT_ID>.iam.gserviceaccount.com`. |
| **Gemini Enterprise publish fails with quota or app error** | The `enterprise-app` engine was created via REST API rather than the Cloud Console UI, skipping initial tenant quota setup. | Create `enterprise-app` through the Gemini Enterprise UI in Google Cloud Console and configure Google Identity under **Settings > Authentication**. |
