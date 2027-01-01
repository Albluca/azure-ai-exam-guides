# Microsoft AI-103, AI-300 & AI-500 Certification Study Guides + Dual-Mode Labs

Complete, exam-ready preparation repository aligned to the **official 2026 Microsoft Learn syllabi** across all three exams:

- **[AI-103 Study Guide](./ai-103/AI-103_STUDY_GUIDE.md)** — *Developing AI Apps and Agents on Azure* (Associate; replaced AI-102; skills measured as of April 16, 2026).
- **[AI-300 Study Guide](./ai-300/AI-300_STUDY_GUIDE.md)** — *Operationalizing Machine Learning and Generative AI Solutions* (Associate; replaced DP-100; skills measured as of November 2026).
- **[AI-500 Study Guide](./ai-500/AI-500_STUDY_GUIDE.md)** — *Designing and Implementing Multi-Agent AI Solutions* (Expert; requires AI-103; skills measured as of July 16, 2026).

---

## Certification Track Comparison

| Dimension | Exam AI-103 | Exam AI-300 | Exam AI-500 |
| --- | --- | --- | --- |
| **Certification** | Azure AI Apps and Agents Developer Associate | Machine Learning Operations Engineer Associate | Multi-Agent AI Solutions Expert |
| **Level & Prereq** | Associate (no prereq) | Associate (no prereq) | **Expert** (requires **AI-103**) |
| **Replaces** | AI-102 (retired June 30, 2026) | DP-100 (retired June 1, 2026) | New expert multi-agent track |
| **Primary Focus** | Building AI apps, agents, vision, speech, text, and RAG pipelines | Operationalizing ML (MLOps) & GenAI (GenAIOps / AIOps) lifecycles | Architecting, orchestrating, evaluating, securing & deploying production multi-agent systems |
| **Core Platform** | Microsoft Foundry (`azure-ai-projects>=2.3.0`), Foundry Tools, AI Search | Azure ML (`azure-ai-ml`), Foundry, MLflow, Bicep, GitHub Actions | Foundry, **Microsoft Agent Framework 1.0**, **MCP**, **A2A**, LangGraph, Container Apps, APIM, **AI Red Teaming Agent** |
| **Passing Score** | 700 / 1000 (annual free renewal) | 700 / 1000 (annual free renewal) | 700 / 1000 (annual free renewal) |
| **Practice Qs** | 23 scenario-based Qs + rationales | 23 scenario-based Qs + rationales | 24 scenario-based Qs + rationales |

### Domain Weight Breakdown

| Exam AI-103 (5 Domains) | Weight | Exam AI-300 (5 Domains) | Weight | Exam AI-500 (4 Domains) | Weight |
| --- | --- | --- | --- | --- | --- |
| Plan & manage Azure AI solution | 25–30% | Design/implement MLOps infra | 15–20% | Architect multi-agent solutions | 15–20% |
| Generative AI & agentic solutions | 30–35% | ML model lifecycle & operations | 25–30% | Develop multi-agent solutions in Azure | 30–35% |
| Computer vision solutions | 10–15% | Design/implement GenAIOps infra | 20–25% | Evaluate, optimize & monitor agents | 20–25% |
| Text analysis solutions | 10–15% | GenAI QA & observability | 10–15% | Secure, govern & deploy agents | 20–25% |
| Information extraction solutions | 10–15% | Optimize GenAI & model perf | 10–15% | — | — |

---

## Repository Structure

```text
azure-ai-exam-guides/
├── README.md
├── pyproject.toml
├── .env.example
├── common/
│   ├── runtime.py                                   # Dual-mode offline/live switcher
│   └── mock_foundry.py                              # Deterministic 2026 Foundry v2 & CU mocks
├── ai-103/
│   ├── AI-103_STUDY_GUIDE.md                        # Complete guide + 23 practice Qs
│   ├── infra/foundry_ai103.bicep
│   └── labs/lab01..lab05_*.py                       # 5 runnable labs
├── ai-300/
│   ├── AI-300_STUDY_GUIDE.md                        # Complete guide + 23 practice Qs
│   ├── infra/
│   │   ├── aml_mlops.bicep
│   │   ├── foundry_genaiops.bicep
│   │   └── github_actions_aiops.yml
│   └── labs/lab01..lab05_*.py                       # 5 runnable labs (real sklearn + mlflow)
├── ai-500/
│   ├── AI-500_STUDY_GUIDE.md                        # Complete guide + 24 practice Qs
│   ├── infra/
│   │   ├── multi_agent_platform.bicep               # Foundry + KV + Cosmos + APIM + ACA
│   │   └── github_actions_ai500_release.yml         # DTAP + Red Team ASR gate + Canary
│   └── labs/
│       ├── lab01_multi_agent_architecture_and_memory.py
│       ├── lab02_orchestration_mcp_a2a_and_caching.py
│       ├── lab03_eval_context_diagnosis_and_cost.py
│       └── lab04_security_obo_guardrails_and_release.py
└── tests/
    ├── test_ai103_labs.py
    ├── test_ai300_labs.py
    ├── test_ai500_labs.py
    └── test_infra_and_guides.py
```

---

## Quickstart

### 1. Run Any Lab Offline (Zero Azure Credentials Required)

Every lab runs immediately out of the box using real local libraries (`scikit-learn`, `mlflow`, `numpy`, `pydantic`, `opentelemetry-api`, `pillow`) plus deterministic offline adapters mirroring 2026 Microsoft Foundry v2 SDKs:

```bash
# AI-103 labs
python3 ai-103/labs/lab01_foundry_setup_and_security.py
python3 ai-103/labs/lab02_foundry_agents_and_rag.py
python3 ai-103/labs/lab03_multimodal_vision_safety.py
python3 ai-103/labs/lab04_text_and_speech_pipelines.py
python3 ai-103/labs/lab05_info_extraction_and_search.py

# AI-300 labs
python3 ai-300/labs/lab01_mlops_workspace_and_assets.py
python3 ai-300/labs/lab02_ml_lifecycle_mlflow_drift.py
python3 ai-300/labs/lab03_genaiops_foundry_deployments.py
python3 ai-300/labs/lab04_genai_eval_and_observability.py
python3 ai-300/labs/lab05_rag_optimization_and_finetuning.py

# AI-500 labs
python3 ai-500/labs/lab01_multi_agent_architecture_and_memory.py
python3 ai-500/labs/lab02_orchestration_mcp_a2a_and_caching.py
python3 ai-500/labs/lab03_eval_context_diagnosis_and_cost.py
python3 ai-500/labs/lab04_security_obo_guardrails_and_release.py
```

### 2. Optional: Switch to Live Azure Mode

```bash
cp .env.example .env
# Populate real endpoints in .env (do NOT commit .env)
pip install -e ".[azure]"
az login
set -a && source .env && set +a
python3 ai-103/labs/lab02_foundry_agents_and_rag.py
```

### 3. Run Verification Checks

```bash
python3 -m pytest -v
ruff check common ai-103/labs ai-300/labs ai-500/labs tests
```
