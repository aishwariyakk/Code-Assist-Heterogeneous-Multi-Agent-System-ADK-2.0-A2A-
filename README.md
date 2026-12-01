# Code Assist: Multi-Agent Incident Research on Google Cloud

When an engineer hits a production error, the answer rarely sits in one place. Context is usually split across old bug tickets, internal runbooks, architecture decision records in Salesforce, GitHub issues, official Google Cloud docs, and Stack Exchange threads.

**Code Assist** brings those sources together behind one chat app in **Gemini Enterprise**. Specialist agents built with different frameworks (**Google ADK 2.0** and **LangGraph**) run across **Vertex AI Agent Runtime**, **Cloud Run**, and **GKE Autopilot**, yet talk to each other as one system over the **Agent2Agent (A2A)** protocol and **Model Context Protocol (MCP)**. It also uses **Vertex AI Memory Bank** to remember each engineer's team and preferences across separate conversations.

> **Looking for the build steps, CLI commands, and code walkthroughs?**
> See **[ARCHITECTURE.md](./ARCHITECTURE.md)** for the detailed component diagrams, prerequisites, implementation phases, code snippets, verification checks, and troubleshooting guide.

---

## 1. End to End System Overview

![Code Assist Multi-Agent Architecture](./images/system-architecture.png)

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

![A2A Protocol and Target Authorization Flow](./images/a2a-runtime-auth.png)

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

![Agent Identity and Agent Gateway Authorization](./images/agent-gateway-security.png)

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
├── images/                # System architecture, A2A runtime auth, and Agent Gateway diagrams
├── ARCHITECTURE.md        # Detailed component diagrams, build phases, CLI commands, code snippets, and troubleshooting
├── .gitignore             # Excludes .env files, credentials, Terraform state, virtualenvs, and local caches
└── README.md              # High level project summary
```

---

## Deep Dive and Deployment Guide

Ready to deploy or inspect the implementation details? Head over to **[ARCHITECTURE.md](./ARCHITECTURE.md)** for:
- Detailed color coded component and parallel request sequence diagrams
- Required CLI tools, GCP APIs, IAM roles, and environment variables
- All 8 implementation phases (Vertex AI Search, Agent Runtime, Cloud Run, GKE Autopilot, ADK 2.0 `Workflow`, Gemini Enterprise, Salesforce OAuth, and Vertex AI Memory Bank)
- Production Python snippets, verification commands, and common troubleshooting fixes
