# Code Assist: Multi-Agent Incident Research on Google Cloud

When an engineer hits a production error, the answer rarely sits in one place. Context is usually split across old bug tickets, internal runbooks, architecture decision records in Salesforce, GitHub issues, official Google Cloud docs, and Stack Exchange threads.

**Code Assist** brings those sources together behind one chat app in **Gemini Enterprise**. Specialist agents built with different frameworks (**Google ADK 2.0** and **LangGraph**) run across **Vertex AI Agent Runtime**, **Cloud Run**, and **GKE Autopilot**, yet talk to each other as one system over the **Agent2Agent (A2A)** protocol and **Model Context Protocol (MCP)**. It also uses **Vertex AI Memory Bank** to remember each engineer's team and preferences across separate conversations.

> **Looking for the build steps, CLI commands, and code walkthroughs?**
> See **[ARCHITECTURE.md](./ARCHITECTURE.md)** for the detailed component topology, request sequence diagram, prerequisites, implementation phases, code snippets, verification checks, and troubleshooting guide.

---

## 1. End to End System Overview

```mermaid
%%{init: {'flowchart': {'curve': 'basis', 'nodeSpacing': 35, 'rankSpacing': 55}}}%%
flowchart LR
    Eng(["👩‍💻 Engineer"])
    GE["✨ Gemini Enterprise
    Web app where users chat"]

    subgraph RootAR["☁️ Google Cloud Agent Runtime"]
        direction TB
        subgraph RootWF["code_assistant (root): ADK 2.0 graph workflow"]
            direction LR
            QE(["query_extractor
            clean_query"])
            FanOut(["fan out"])
            Join(["join"])
            Synth(["synthesizer"])
        end
    end

    subgraph ARSpec["☁️ Agent Runtime"]
        GH["🐙 github_agent
        ADK + MCP"]
    end

    subgraph CRSpec["☁️ Cloud Run"]
        direction TB
        SE["💬 stackexchange_agent
        LangGraph + a2a-sdk"]
        SF["🏢 salesforce_agent
        ADK + Salesforce REST / SOSL"]
    end

    subgraph GKESpec["☸️ GKE Autopilot"]
        BQ["🐞 bug_db_agent
        ADK + BigQuery
        (generated with Antigravity)"]
    end

    subgraph LocalSpec["📦 Local (in the root)"]
        MS["🔎 manual_search
        local ADK tool"]
    end

    MemBank[("🧠 Vertex AI
    Memory Bank")]
    VAIS["🔎 Vertex AI Search
    internal handbook"]
    DevKnow["📘 Developer Knowledge
    MCP + Skill Registry
    (official Google docs)"]

    %% [0-3] Core workflow spine
    Eng -->|"query"| GE
    GE -->|"query"| QE
    QE --> FanOut
    Join --> Synth
    %% [4] Response back to Gemini Enterprise
    Synth -->|"response"| GE

    %% [5-9] Parallel dispatch (A2A + local)
    FanOut -->|"A2A"| GH
    FanOut -->|"A2A"| SE
    FanOut -->|"A2A"| SF
    FanOut -->|"A2A"| BQ
    FanOut -.-> MS

    %% [10-14] Specialist results returning to JoinNode
    GH -->|"results"| Join
    SE -->|"results"| Join
    SF -->|"results"| Join
    BQ -->|"results"| Join
    MS -.->|"results"| Join

    %% [15-17] Memory and knowledge backends
    SF -->|"long term memory"| MemBank
    MS --> VAIS
    MS --> DevKnow

    %% Professional Google Cloud Palette
    classDef entryNode fill:#334155,stroke:#0f172a,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef portalNode fill:#4f46e5,stroke:#312e81,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef graphStep fill:#1d4ed8,stroke:#1e3a8a,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef synthNode fill:#d97706,stroke:#78350f,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef arCard fill:#059669,stroke:#064e3b,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef crCard fill:#2563eb,stroke:#1e3a8a,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef gkeCard fill:#ea580c,stroke:#7c2d12,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef localCard fill:#475569,stroke:#1e293b,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef storeCard fill:#7c3aed,stroke:#4c1d95,stroke-width:2px,color:#ffffff,font-weight:bold

    class Eng entryNode
    class GE portalNode
    class QE,FanOut,Join graphStep
    class Synth synthNode
    class GH arCard
    class SE,SF crCard
    class BQ gkeCard
    class MS localCard
    class MemBank,VAIS,DevKnow storeCard

    style RootAR fill:#f1f5f9,stroke:#64748b,stroke-width:2px,color:#0f172a
    style RootWF fill:#ffffff,stroke:#94a3b8,stroke-width:1.5px,color:#0f172a
    style ARSpec fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    style CRSpec fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    style GKESpec fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
    style LocalSpec fill:#e2e8f0,stroke:#64748b,stroke-width:2px,color:#1e293b

    linkStyle 0,1,2,3 stroke:#475569,stroke-width:2px
    linkStyle 4 stroke:#d97706,stroke-width:2.5px
    linkStyle 5,6,7,8 stroke:#2563eb,stroke-width:2px
    linkStyle 9 stroke:#64748b,stroke-width:2px
    linkStyle 10,11,12,13 stroke:#059669,stroke-width:2px
    linkStyle 14 stroke:#64748b,stroke-width:2px
    linkStyle 15,16,17 stroke:#7c3aed,stroke-width:2px
```

An engineer chats with **Code Assist** inside **Gemini Enterprise**. The root `code_assistant` workflow runs on **Vertex AI Agent Runtime** as an ADK 2.0 graph:

1. **`query_extractor`** turns raw stack traces and error logs into focused search queries.
2. **Parallel dispatch** runs five research branches at the same time:
   - **`github_agent` (Vertex AI Agent Runtime):** ADK agent connected to GitHub's hosted MCP server for repository and issue search.
   - **`stackexchange_agent` (Cloud Run):** LangGraph service wrapped in `a2a-sdk` that searches community Q&A without needing an LLM call.
   - **`salesforce_agent` (Cloud Run):** ADK agent that queries architecture docs in Salesforce Files (REST and SOSL) and personalizes results per user through **Vertex AI Memory Bank**.
   - **`bug_db_agent` (GKE Autopilot):** ADK agent generated from a prompt spec that runs semantic `VECTOR_SEARCH` over past incidents in **BigQuery**.
   - **`manual_search` (Local node in root):** Searches internal handbooks in **Vertex AI Search** and official Google Cloud documentation through **Developer Knowledge MCP** and **GCP Skill Registry**.
3. **`join` and `synthesizer`** wait for every branch to return, combine the findings, and stream one cited answer back to the engineer.

---

## 2. Cross Runtime A2A Discovery and Authorization

```mermaid
%%{init: {'flowchart': {'curve': 'basis', 'nodeSpacing': 45, 'rankSpacing': 45}}}%%
flowchart TB
    Root(["RemoteA2aAgent (root)"])
    Step1["1. Resolve card
    /.well-known/agent-card.json"]
    Step2["2. Send message
    JSON-RPC"]

    ARTarget["☁️ Agent Runtime
    access token"]
    CRPublic["☁️ Cloud Run (public)
    no auth"]
    CRPrivate["🔒 Cloud Run (private)
    ID token + roles/run.invoker"]
    GKETarget["☸️ GKE (public)
    no auth"]

    AuthGate{{"Authorized?
    (Same protocol; credentials differ by target)"}}

    R401(["401 Unauthorized
    no token"])
    R200(["200 OK
    request accepted"])
    R403(["403 Permission Denied
    no IAM grant"])

    %% [0-1] Shared A2A client steps
    Root --> Step1
    Step1 --> Step2

    %% [2-5] Target specific transport auth
    Step2 -->|"always authenticated"| ARTarget
    Step2 -->|"in this build"| CRPublic
    CRPublic -.->|"production alternative"| CRPrivate
    Step2 --> GKETarget

    %% [6-9] Authorization evaluation
    ARTarget --> AuthGate
    CRPublic --> AuthGate
    CRPrivate -.-> AuthGate
    GKETarget --> AuthGate

    %% [10-12] HTTP status outcomes
    AuthGate -->|"missing token"| R401
    AuthGate -->|"authorized"| R200
    AuthGate -->|"missing IAM role"| R403

    classDef rootCaller fill:#15803d,stroke:#14532d,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef protoStep fill:#2563eb,stroke:#1e3a8a,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef arBox fill:#059669,stroke:#064e3b,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef crPubBox fill:#ea580c,stroke:#7c2d12,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef crPrivBox fill:#475569,stroke:#1e293b,stroke-width:2px,stroke-dasharray:5,color:#ffffff
    classDef gkeBox fill:#0284c7,stroke:#0c4a6e,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef gateHex fill:#1e293b,stroke:#0f172a,stroke-width:2.5px,color:#ffffff,font-weight:bold
    classDef err401 fill:#dc2626,stroke:#7f1d1d,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef ok200 fill:#16a34a,stroke:#14532d,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef err403 fill:#d97706,stroke:#78350f,stroke-width:2px,color:#ffffff,font-weight:bold

    class Root rootCaller
    class Step1,Step2 protoStep
    class ARTarget arBox
    class CRPublic crPubBox
    class CRPrivate crPrivBox
    class GKETarget gkeBox
    class AuthGate gateHex
    class R401 err401
    class R200 ok200
    class R403 err403

    linkStyle 0,1,2,3,5,6,7,9 stroke:#334155,stroke-width:2px
    linkStyle 4,8 stroke:#64748b,stroke-width:2px
    linkStyle 10 stroke:#dc2626,stroke-width:2.5px
    linkStyle 11 stroke:#16a34a,stroke-width:2.5px
    linkStyle 12 stroke:#d97706,stroke-width:2.5px
```

Every remote specialist exposes an HTTP Agent Card (`/.well-known/agent-card.json`) and accepts standard `JSON-RPC` messages. The protocol stays identical across targets while authentication adapts to each hosting environment:

| Agent | Framework | Hosting Target | A2A Variant | How Caller Requests Are Authorized |
| :--- | :--- | :--- | :--- | :--- |
| **`code_assistant` (Root)** | ADK 2.0 `Workflow` | Vertex AI Agent Runtime | ADK A2A Extension | Google Identity login through Gemini Enterprise + IAM |
| **`github_agent`** | ADK + `McpToolset` | Vertex AI Agent Runtime | ADK A2A (`use_legacy=False`) | Always authenticated with an OAuth2 access token (`roles/aiplatform.user`) |
| **`stackexchange_agent`** | LangGraph + `a2a-sdk` 1.x | Cloud Run | Standard A2A (`v0.3` and `v1.0`) | Public HTTPS in this build (supports private Cloud Run with OIDC ID tokens + `roles/run.invoker`) |
| **`salesforce_agent`** | ADK + Memory Bank | Cloud Run | ADK A2A + `user_id` metadata | Public HTTPS at ingress; uses OAuth 2.0 and ADC internally |
| **`bug_db_agent` (`bq_agent`)** | ADK + BigQuery | GKE Autopilot | ADK A2A (`use_legacy=False`) | Public Kubernetes `LoadBalancer` (`:8080`); pod uses GKE Workload Identity |
| **`manual_search_agent`** | ADK `LlmAgent` | Local inside Root | Local Graph Node | Reasoning Engine service agent ADC (`roles/discoveryengine.viewer`, `roles/aiplatform.user`) |

---

## 3. Enterprise Zero Trust Pattern: Agent Identity and Agent Gateway

```mermaid
%%{init: {'flowchart': {'curve': 'basis', 'nodeSpacing': 50, 'rankSpacing': 45}}}%%
flowchart TB
    Src["🛡️ Source agent
    SPIFFE agent identity"]

    GW["🚪 Agent Gateway
    IAP: mTLS + DPoP"]

    IAM{{"🔐 IAM allow or deny
    Agent Registry (roles/iap.egressor)"}}

    Target(["☁️ Target agent
    request delivered"])

    Deny(["🚫 403 Permission Denied
    request blocked"])

    Src -->|"mTLS"| GW
    GW -->|"check"| IAM
    IAM -->|"allow"| Target
    IAM -->|"deny"| Deny

    classDef srcCard fill:#059669,stroke:#064e3b,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef gwCard fill:#d97706,stroke:#78350f,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef iamHex fill:#2563eb,stroke:#1e3a8a,stroke-width:2.5px,color:#ffffff,font-weight:bold
    classDef allowCard fill:#16a34a,stroke:#14532d,stroke-width:2px,color:#ffffff,font-weight:bold
    classDef denyCard fill:#dc2626,stroke:#7f1d1d,stroke-width:2px,color:#ffffff,font-weight:bold

    class Src srcCard
    class GW gwCard
    class IAM iamHex
    class Target allowCard
    class Deny denyCard

    linkStyle 0,1 stroke:#334155,stroke-width:2.5px
    linkStyle 2 stroke:#16a34a,stroke-width:2.5px
    linkStyle 3 stroke:#dc2626,stroke-width:2.5px
```

For stricter enterprise environments where public endpoints or shared service account tokens are not desirable, Google Cloud provides **Agent Identity** and **Agent Gateway** (Preview):

- **Cryptographic Workload Identity:** Each agent receives a verifiable **SPIFFE** agent identity rather than managing static keys.
- **Mutual TLS and Token Binding:** Traffic passes over `mTLS` into **Agent Gateway**, where Identity Aware Proxy (IAP) validates both `mTLS` and `DPoP` proof of possession.
- **Central Access Policy:** **Agent Registry** evaluates IAM allow and deny rules (`roles/iap.egressor`) before forwarding traffic to the target agent or rejecting unauthorized callers with `403 Permission Denied`.

---

## Tech Stack at a Glance

| Layer | Google Cloud Services and Open Standards |
| :--- | :--- |
| **Agent Frameworks** | Google Agent Development Kit (ADK 2.0 `Workflow` and `JoinNode`), LangGraph, Starlette |
| **Interop Protocols** | Agent2Agent (`a2a-sdk` `JSON-RPC` and Agent Cards), Model Context Protocol (Streamable HTTP MCP) |
| **Models and Memory** | Gemini 3.5 Flash (`gemini-3.5-flash`), Vertex AI Embeddings (`text-embedding-004`), Vertex AI Memory Bank |
| **Compute Runtimes** | Vertex AI Agent Runtime (Reasoning Engines), Cloud Run, GKE Autopilot |
| **Knowledge and Data** | BigQuery (`VECTOR_SEARCH`), Vertex AI Search (Discovery Engine), GCP Skill Registry, Cloud Storage, Salesforce Files |
| **Portal and Tooling** | Gemini Enterprise, `google-agents-cli` (`agents-cli`), `uv`, Terraform |

---

## Repository Structure

```text
.
├── code-assistant/        # Root ADK 2.0 Workflow orchestrator, ADC auth helper, callbacks, and Skill Registry publisher
├── github-agent/          # ADK specialist querying the remote GitHub MCP server on Vertex AI Agent Runtime
├── stackexchange-agent/   # LangGraph specialist served through an a2a-sdk 1.x Starlette app on Cloud Run
├── bq-agent/              # ADK specialist running BigQuery VECTOR_SEARCH on GKE Autopilot (with Terraform)
├── salesforce-agent/      # ADK specialist searching Salesforce Files with Vertex AI Memory Bank on Cloud Run
├── ARCHITECTURE.md        # Detailed component topology, build phases, CLI commands, code snippets, and troubleshooting
├── .gitignore             # Excludes .env files, credentials, Terraform state, virtualenvs, and local caches
└── README.md              # High level project summary and architecture diagrams
```

---

## Deep Dive and Deployment Guide

Ready to deploy or inspect the implementation details? Head over to **[ARCHITECTURE.md](./ARCHITECTURE.md)** for:
- Detailed component topology and parallel request sequence diagrams
- Required CLI tools, GCP APIs, IAM roles, and environment variables
- All 8 implementation phases (Vertex AI Search, Agent Runtime, Cloud Run, GKE Autopilot, ADK 2.0 `Workflow`, Gemini Enterprise, Salesforce OAuth, and Vertex AI Memory Bank)
- Production Python snippets, verification commands, and common troubleshooting fixes
