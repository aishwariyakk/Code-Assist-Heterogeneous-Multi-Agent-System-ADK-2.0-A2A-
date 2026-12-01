# Code Assist: Multi-Agent Incident Research on Google Cloud

When an engineer hits a production error, the answer rarely lives in one place. Half the story might sit in an old bug ticket, a runbook in Cloud Storage, or an architecture decision record in Salesforce, while the actual workaround is buried in a GitHub issue or a Stack Exchange thread.

**Code Assist** brings all of those sources together behind one chat interface in **Gemini Enterprise**. It uses the **Agent2Agent (A2A)** protocol and **Model Context Protocol (MCP)** so specialist agents built with different frameworks (**Google ADK 2.0** and **LangGraph**) and deployed on different Google Cloud services (**Vertex AI Agent Runtime**, **Cloud Run**, and **GKE Autopilot**) can work together in parallel and return one clear answer with citations. It also uses **Vertex AI Memory Bank** to remember team context for each engineer across conversations.

---

## High Level Design Architecture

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

### How a Request Flows Through the System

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

### Runtime and Protocol Summary

Every remote specialist publishes a standard A2A Agent Card (`/.well-known/agent-card.json` or `/a2a/app/.well-known/agent-card.json`) and speaks JSON-RPC over HTTP. Because of that shared contract, the root workflow does not care which framework or compute service sits behind each URL:

| Component | Framework | Hosting Service | A2A Variant | Authentication |
| :--- | :--- | :--- | :--- | :--- |
| **`code_assistant` (Root)** | ADK 2.0 `Workflow` | Vertex AI Agent Runtime | ADK A2A Extension | Google Identity through Gemini Enterprise + IAM |
| **`github_agent`** | ADK + `McpToolset` | Vertex AI Agent Runtime | ADK A2A (`use_legacy=False`) | OAuth2 token from `GoogleADCAuth` (`roles/aiplatform.user`) |
| **`stackexchange_agent`** | LangGraph + `a2a-sdk` 1.x | Cloud Run | Standard A2A (`v0.3` and `v1.0` card) | Public HTTPS (`--allow-unauthenticated`) |
| **`bq_agent`** | ADK + `google-cloud-bigquery` | GKE Autopilot | ADK A2A (`use_legacy=False`) | Public Kubernetes `LoadBalancer` (`:8080`); uses GKE Workload Identity for GCP calls |
| **`salesforce_agent`** | ADK + `VertexAiMemoryBankService` | Cloud Run | ADK A2A (`use_legacy=False`) + `user_id` metadata | Public HTTPS (`allUsers` `roles/run.invoker`); uses OAuth 2.0 + ADC internally |
| **`manual_search_agent`** | ADK `LlmAgent` (Local) | Vertex AI Agent Runtime | Local Graph Node | Reasoning Engine Service Agent ADC (`roles/discoveryengine.viewer`, `roles/aiplatform.user`) |

---

## Repository Layout

```text
.
├── code-assistant/        # Root ADK 2.0 Workflow orchestrator, ADC auth helper, callbacks, and Skill Registry script
├── github-agent/          # ADK specialist that queries the remote GitHub MCP server on Agent Runtime
├── stackexchange-agent/   # LangGraph specialist wrapped in an a2a-sdk 1.x Starlette server for Cloud Run
├── bq-agent/              # ADK specialist running BigQuery VECTOR_SEARCH on GKE Autopilot (with Terraform)
├── salesforce-agent/      # ADK specialist searching Salesforce Files with Vertex AI Memory Bank on Cloud Run
├── .gitignore             # Excludes .env files, credentials, Terraform state, virtualenvs, and build caches
└── README.md              # Architecture overview and implementation guide
```

---

## Tech Stack and Google Cloud Services

| Technology / Service | Category | Role in This Project |
| :--- | :--- | :--- |
| **Google Agent Development Kit (ADK 2.0)** | Agent Framework | Runs the root `Workflow` graph (`JoinNode` parallel coordination), `RemoteA2aAgent` clients, and four specialist agents. |
| **Agent2Agent (A2A) Protocol (`a2a-sdk`)** | Agent Protocol | Provides Agent Card discovery and JSON-RPC messaging between ADK and LangGraph services. |
| **Model Context Protocol (MCP)** | Tool Protocol | Connects agents to remote tool servers (`GitHub Copilot MCP` and `Google Developer Knowledge MCP`) over Streamable HTTP. |
| **LangGraph and Starlette** | Agent Framework | Runs a fast Stack Exchange search workflow without an LLM, served through an `a2a-sdk` ASGI app. |
| **Gemini 3.5 Flash (`gemini-3.5-flash`)** | Foundation Model | Handles query extraction, tool selection, and final answer synthesis on Vertex AI. |
| **Vertex AI Agent Runtime** | Managed Compute | Hosts `github_agent` and the root `code_assistant` as managed Reasoning Engines. |
| **Google Cloud Run** | Serverless Containers | Runs `stackexchange_agent` and `salesforce_agent` as stateless HTTP container services that scale down when idle. |
| **Google Kubernetes Engine (GKE Autopilot)** | Kubernetes | Runs `bq_agent` behind an external `LoadBalancer` with GKE Workload Identity. |
| **BigQuery and Vertex AI Embeddings** | Vector Search | Stores 768 dimensional `text-embedding-004` vectors of past bugs and runs cosine `VECTOR_SEARCH` queries. |
| **Vertex AI Search (Discovery Engine)** | Enterprise Search | Indexes internal engineering handbooks and runbooks stored in Cloud Storage (`code-manuals-datastore`). |
| **GCP Skill Registry** | Dynamic Skills | Stores reusable prompt instructions (`using-developer-knowledge-mcp`) loaded on demand through `SkillToolset`. |
| **Vertex AI Memory Bank** | User Memory | Extracts and recalls durable facts per user across separate conversations for `salesforce_agent`. |
| **Gemini Enterprise** | Chat Portal | Provides the web chat UI, Google Identity login, and user permissions for the root agent. |
| **`google-agents-cli` (`agents-cli`) and `uv`** | Developer Tooling | Handles local testing, packaging, deployment, and publishing across GCP runtimes. |
| **Terraform** | Infrastructure as Code | Creates the GKE Autopilot cluster, Artifact Registry repo, Kubernetes manifests, and IAM bindings. |

---

## Prerequisites

### 1. CLI Tools
- **Google Cloud SDK (`gcloud`)** signed in to a project with billing enabled
- **Python 3.11+** and **[`uv`](https://docs.astral.sh/uv/)** for Python package and tool management
- **`google-agents-cli`** (`uv tool install google-agents-cli`)
- **Terraform >= 1.5** (used when deploying `bq-agent` to GKE Autopilot)
- **`kubectl`** and `gke-gcloud-auth-plugin` (optional, for checking GKE pods and services)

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
  - `roles/bigquery.jobUser` and `roles/bigquery.dataViewer` (executes `VECTOR_SEARCH` queries)
  - `roles/aiplatform.user` (generates `text-embedding-004` query embeddings and calls Gemini)

### 4. Environment Variables
| Variable | Used By | Purpose |
| :--- | :--- | :--- |
| `GOOGLE_CLOUD_PROJECT` | All Agents | Your Google Cloud Project ID (`<YOUR_PROJECT_ID>`) |
| `GOOGLE_CLOUD_LOCATION` | ADK Agents | Vertex AI Gemini location (`global`) |
| `MODEL` | ADK Agents | Gemini model name (`gemini-3.5-flash`) |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | `github-agent` | Classic GitHub PAT (`<GITHUB_TOKEN>`) with `repo` and `read:org` read permissions |
| `SALESFORCE_DOMAIN` | `salesforce-agent` | Salesforce My Domain hostname (for example `<YOUR_DOMAIN>.develop.my.salesforce.com`, without `https://`) |
| `SALESFORCE_CLIENT_ID` | `salesforce-agent` | Salesforce External Client App Consumer Key (`<SALESFORCE_CLIENT_ID>`) |
| `SALESFORCE_CLIENT_SECRET` | `salesforce-agent` | Salesforce External Client App Consumer Secret (`<SALESFORCE_CLIENT_SECRET>`) |
| `MEMORY_BANK_ID` | `salesforce-agent` | Vertex AI Memory Bank ID (`<MEMORY_BANK_ID>`) |
| `GITHUB_AGENT_URL`, `STACKEXCHANGE_AGENT_URL`, `BQ_AGENT_URL`, `SALESFORCE_AGENT_URL` | `code-assistant` | Full A2A Agent Card URLs (`.../.well-known/agent-card.json`) for the four remote specialists |

---

## Implementation Guide

### Phase 1: Set Up the Environment and Vertex AI Search

Start by logging in with `gcloud`, setting up Application Default Credentials (ADC), installing `agents-cli`, and creating the **Vertex AI Search** datastore (`code-manuals-datastore`) for internal engineering manuals stored in Cloud Storage.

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

Create `code-manuals-datastore` and start importing the markdown runbooks from your GCS bucket:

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

**What to check:** The second `curl` response should return a JSON object with an `operations/...` name and no `403` or `404` error. If the new datastore takes a few seconds to register, wait 10 seconds and run the import command again.

---

### Phase 2: Deploy the GitHub Specialist to Vertex AI Agent Runtime

`github-agent` is an ADK agent that connects to GitHub's hosted MCP server (`https://api.githubcopilot.com/mcp/`) through `McpToolset`. Passing `tool_filter` keeps the agent strictly focused on safe search and read operations rather than exposing dozens of write tools to the model.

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

# Check deployment progress until the status reaches READY (usually 5 to 10 minutes)
agents-cli deploy --status
```

#### Verify It Works
```bash
export GITHUB_AGENT_URL="<GITHUB_AGENT_CARD_URL>"

# 1. Fetch the A2A Agent Card using an OAuth bearer token
curl -sS -H "Authorization: Bearer $(gcloud auth print-access-token)" "${GITHUB_AGENT_URL}" | python3 -m json.tool

# 2. Send a test prompt to the deployed Reasoning Engine
export GITHUB_ENGINE_URL=$(echo "${GITHUB_AGENT_URL}" | sed -E 's#/reasoningEngines/v1/#/v1/#; s#/api/.*##')
agents-cli run --url "${GITHUB_ENGINE_URL}" --mode adk "Find the google/adk-python repository"
```

---

### Phase 3: Deploy the LangGraph Stack Exchange Agent to Cloud Run

To show that A2A works across different agent frameworks, `stackexchange-agent` is written in **LangGraph** rather than ADK. It runs a straightforward `StateGraph` that queries the Stack Exchange API directly without calling an LLM, wrapped in a Starlette server using `a2a-sdk` 1.x.

One practical detail matters here: ADK's `RemoteA2aAgent` currently expects the A2A `0.3` card layout, while `a2a-sdk` 1.x defaults to `1.0`. Advertising both `1.0` and `0.3` in `supported_interfaces` and turning on `enable_v0_3_compat=True` lets callers on either version talk to the service cleanly.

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
cd ../stackexchange-agent

# Build the container image with Cloud Build
gcloud builds submit --tag "${REGION}-docker.pkg.dev/${PROJECT_ID}/agents/stackexchange-agent:latest"

# Deploy as a public Cloud Run service
gcloud run deploy stackexchange-agent \
  --image "${REGION}-docker.pkg.dev/${PROJECT_ID}/agents/stackexchange-agent:latest" \
  --region "${REGION}" \
  --allow-unauthenticated \
  --port 8080

# Set PUBLIC_URL so the Agent Card points callers to the external HTTPS URL
export SE_URL=$(gcloud run services describe stackexchange-agent --region "${REGION}" --format='value(status.url)')
gcloud run services update stackexchange-agent --region "${REGION}" --set-env-vars "PUBLIC_URL=${SE_URL}"
```

#### Verify It Works
```bash
export STACKEXCHANGE_AGENT_URL="${SE_URL}/.well-known/agent-card.json"
curl -sS "${STACKEXCHANGE_AGENT_URL}" | python3 -m json.tool
```
Check that the JSON output lists the `search_stackexchange` skill, includes the `0.3` fields (`url` and `preferredTransport`), and shows both `1.0` and `0.3` under `supportedInterfaces`.

---

### Phase 4: Deploy the BigQuery Bug Search Agent to GKE Autopilot

`bq-agent` searches past production bug reports stored in BigQuery (`code_assist_bugs.known_bugs` in `us-central1`). Each incoming question is embedded with `text-embedding-004` (768 dimensions) so it matches the `description_embedding` column already stored in the table, and BigQuery `VECTOR_SEARCH` finds the closest past incidents by cosine distance.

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

#### Provision GKE Autopilot and Deploy
```bash
# Install agents-cli skills and check Terraform
agents-cli setup --agent all
terraform -version

cd ../bq-agent
agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project

# Grant BigQuery permissions to the GKE Workload Identity service account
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
curl -sS "${BQ_AGENT_URL}" | python3 -m json.tool

BQ_BASE_URL="http://<EXTERNAL_IP>:8080"
agents-cli run --url "${BQ_BASE_URL}" --mode a2a "Have we seen a memory leak in a background worker before?"
```
You should get back a specific `BUG-XXXX` record from BigQuery along with how that bug was resolved.

---

### Phase 5: Wire Everything Together in an ADK 2.0 Workflow

The root `code-assistant` project coordinates all five research branches in parallel using ADK 2.0's `Workflow` and `JoinNode`:

1. **`capture_response_to_state` (`app/callbacks.py`):** Unlike local `LlmAgent` nodes, `RemoteA2aAgent` does not have an `output_key` parameter. Attaching an `after_agent_callback` grabs each remote agent's text reply from the session events and saves it into `callback_context.state[state_key]` for the synthesizer to read.
2. **`GoogleADCAuth` (`app/auth.py`):** Custom `httpx.Auth` class that attaches and refreshes Google OAuth2 bearer tokens from Application Default Credentials. Locally it uses your developer login; on Agent Runtime it automatically uses the Reasoning Engine service account.
3. **`Workflow` and `JoinNode` (`app/agent.py`):** Sends the incoming prompt to `query_extractor`, dispatches all five branches concurrently, waits at `merge = JoinNode(name="merge")` until every branch has finished, and then runs `code_assist_synthesizer`.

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

#### Publish the Developer Knowledge Skill and Test Locally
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

# Upload the Developer Knowledge MCP skill into GCP Skill Registry
uv run python scripts/publish_skill.py \
  --project "${PROJECT_ID}" \
  --location us-central1

# Install dependencies and open the local ADK Playground
agents-cli install
agents-cli playground
```

**What to check:** In the Playground UI, ask *"Our FastAPI service throws a 500 on startup after a dependency bump. What's the fix?"* Watch all parallel nodes run, pause at `merge`, and pass their findings to `code_assist_synthesizer`, which returns one combined answer citing the Bug Database, Engineering Handbook, GitHub, and Stack Exchange.

---

### Phase 6: Deploy the Root Agent and Publish to Gemini Enterprise

Once the workflow runs cleanly on your machine, deploy `code-assistant` to Vertex AI Agent Runtime, grant its runtime service account permission to call `github-agent` and Vertex AI Search, and register the agent in **Gemini Enterprise**.

```bash
cd ~/agents/code-assistant

# Remove local .venv first so external Python symlinks do not break packaging
rm -rf .venv

agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

agents-cli deploy --status
```

#### Grant Runtime IAM Roles
```bash
gcloud beta services identity create --service=aiplatform.googleapis.com --project="${PROJECT_ID}"

export PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')

# Needed to call github-agent on Agent Runtime and read from Skill Registry
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"

# Needed to search code-manuals-datastore in Vertex AI Search
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/discoveryengine.viewer"
```

#### Register in Gemini Enterprise
1. Open **Gemini Enterprise** in the Google Cloud Console and create a `global` app with the ID `enterprise-app`.
2. Go to **Settings > Authentication** and enable **Google Identity** for the `global` location.
3. Publish the deployed Reasoning Engine to your Gemini Enterprise app:

```bash
cd ~/agents/code-assistant
agents-cli publish gemini-enterprise \
  --gemini-enterprise-app-id "projects/${PROJECT_NUMBER}/locations/global/collections/default_collection/engines/enterprise-app" \
  --display-name "Code Assist" \
  --description "Researches a production error across a bug database, the engineering handbook, Salesforce, GitHub, and Stack Exchange, and returns one cited fix."
```

**What to check:** Grant your user the **Agent User** role in Gemini Enterprise, open the web app URL, and ask *"A CloudSQL connection fails with 'too many connections' under load. Have we hit this incident before, what does the engineering handbook recommend, and what are the known fixes?"* Confirm the chat response cites findings from multiple sources.

---

### Phase 7: Add the Salesforce Specialist Agent on Cloud Run

`salesforce-agent` searches architecture decision records (ADRs) and policy files stored in **Salesforce Files** (`ContentVersion`). It authenticates with the OAuth 2.0 `client_credentials` grant, runs SOSL search across file contents, and downloads matching `.pdf`, `.docx`, or `.md` files to pull relevant excerpts.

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

#### Deploy to Cloud Run and Connect to Root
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

Put the new `SALESFORCE_AGENT_URL` into `~/agents/code-assistant/.env` and redeploy `code-assistant`.

**Verify It Works:**
```bash
cd ~/agents/salesforce-agent
agents-cli run --url "${SF_URL}" --mode a2a "ADR-007"
```

---

### Phase 8: Add Persistent User Memory with Vertex AI Memory Bank

Out of the box, public A2A calls do not carry a user identity, so a downstream service assigns every chat a throwaway ID (`A2A_USER_{context_id}`). To let `salesforce-agent` remember an engineer's team and preferences across separate chats, three pieces work together:
1. **Forward `user_id` from Root (`code-assistant/app/app_utils/a2a.py`):** `user_id_meta_provider` attaches `{"user_id": ctx.user_id}` to outgoing A2A request metadata.
2. **Read `user_id` in the Specialist (`salesforce-agent/app/app_utils/a2a.py`):** `_user_scoped_request_converter` reads `request.metadata["user_id"]` and sets `run_request.user_id`.
3. **Load and Save Memories (`salesforce-agent/app/agent.py`):** `PreloadMemoryTool()` pulls saved facts for that user at the start of each turn, and `generate_memories_callback` calls `await callback_context.add_session_to_memory()` after each turn finishes.

#### Core Code (`salesforce-agent/app/app_utils/a2a.py` and `app/agent.py`)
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

#### Create the Memory Bank and Redeploy
```bash
cd ~/agents/salesforce-agent

GOOGLE_CLOUD_PROJECT="${PROJECT_ID}" \
MEMORY_BANK_LOCATION="us-central1" \
uv run python scripts/create_memory_bank.py

# Add the returned MEMORY_BANK_ID and location to .env
cat << EOF >> .env
MEMORY_BANK_ID=<MEMORY_BANK_ID>
MEMORY_BANK_LOCATION=us-central1
EOF

# Redeploy salesforce-agent and restore public invoker access
agents-cli deploy --project "${PROJECT_ID}" --region "${REGION}" --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

gcloud run services add-iam-policy-binding salesforce-agent \
  --region="${REGION}" --member="allUsers" --role="roles/run.invoker"

# Redeploy code-assistant so it forwards user_id in A2A metadata
cd ~/agents/code-assistant
rm -rf .venv
agents-cli deploy --project "${PROJECT_ID}" --no-confirm-project --no-wait \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

**What to check:**
1. Open Gemini Enterprise and tell the agent: *"I'm on the Payments team and I only care about Spanner documents."*
2. Give Memory Bank about 60 seconds to extract and store that fact in the background, then open a **new** chat thread and ask about architecture policies without mentioning Payments or Spanner.
3. Verify the answer prioritizes Spanner docs for your team, and check the stored memory entries under **Google Cloud Console > Agent Platform > Memory Bank**.

---

## Lessons Learned and Troubleshooting

### Practical Takeaways
- **Agent Cards Keep Services Loosely Coupled:** Whether a team writes their agent in ADK on Agent Runtime, LangGraph on Cloud Run, or ADK on GKE, the root workflow integrates with all of them the same way: one Agent Card URL and standard JSON-RPC messages.
- **Always Pair Parallel Branches with `JoinNode`:** In ADK 2.0 `Workflow` graphs, wiring multiple parallel agents directly into a synthesizer causes the synthesizer to fire five separate times as each branch finishes. Placing a `JoinNode` in between acts as a barrier, while `after_agent_callback` copies each `RemoteA2aAgent` response into shared session state.
- **Pass User Identity Explicitly Over A2A:** When a portal like Gemini Enterprise authenticates the user at the front door, forwarding `ctx.user_id` inside A2A metadata lets downstream services personalize responses with Vertex AI Memory Bank even across stateless HTTP calls.

### Common Issues and Fixes
| Symptom | Why It Happens | How to Fix It |
| :--- | :--- | :--- |
| **Root ADK agent fails to parse the `stackexchange-agent` card** | `a2a-sdk` 1.x puts endpoint details inside `supportedInterfaces`, while ADK's client parser still reads `0.3` fields. | Include both `1.0` and `0.3` `AgentInterface` entries on `AgentCard` and pass `enable_v0_3_compat=True` to `create_jsonrpc_routes`. |
| **`403 Permission Denied` calling `github-agent` or `code-manuals-datastore` after deployment** | Locally, `google.auth.default()` uses your personal credentials. On Agent Runtime, it runs as `service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`. | Create the Vertex AI service identity (`gcloud beta services identity create --service=aiplatform.googleapis.com`) and grant it `roles/aiplatform.user` and `roles/discoveryengine.viewer`. |
| **`service account info is missing 'email' field` during `agents-cli deploy`** | Python SDKs use Application Default Credentials (ADC), which expire independently of `gcloud auth login`. | Run `gcloud auth application-default login` and run the deploy command again. |
| **Agent Runtime packaging fails on `.venv/bin/python`** | Running `agents-cli install` or `playground` creates a local `.venv` containing symlinks to Python binaries outside the project folder. | Delete `.venv` (`rm -rf .venv`) before running `agents-cli deploy`. |
| **`404 Not Found` when calling Skill Registry or Memory Bank** | Gemini models work on the `global` endpoint (`GOOGLE_CLOUD_LOCATION=global`), but Skill Registry and Memory Bank only exist in regional endpoints. | Set `SKILL_REGISTRY_LOCATION=us-central1` and `MEMORY_BANK_LOCATION=us-central1` alongside `GOOGLE_CLOUD_LOCATION=global`. |
| **Cloud Run returns `403 Forbidden` after redeploying `salesforce-agent`** | Running `agents-cli deploy` reapplies Terraform settings and removes manual `allUsers` IAM bindings. | Run `gcloud run services add-iam-policy-binding salesforce-agent --region=${REGION} --member=allUsers --role=roles/run.invoker` after each deploy. |
| **First GKE deploy fails with `Unauthorized` on Kubernetes resources** | When Terraform finishes creating a brand new GKE Autopilot cluster, cluster credentials can take a moment to settle. | Run `agents-cli deploy` a second time; Terraform picks up the existing cluster from state and finishes creating the Kubernetes resources. |
| **`VECTOR_SEARCH` in `bq-agent` returns empty or irrelevant bugs** | Either the query embedding model/dimensions do not match the table vectors, or `bq-agent-app` is missing BigQuery IAM roles. | Use `text-embedding-004` (768 dimensions) in `us-central1`, and grant `roles/bigquery.jobUser` plus `roles/bigquery.dataViewer` to `bq-agent-app@<YOUR_PROJECT_ID>.iam.gserviceaccount.com`. |
