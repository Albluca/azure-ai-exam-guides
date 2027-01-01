# Microsoft AI-103 & AI-300 Certification Study Guides + Dual-Mode Labs

Complete, exam-ready preparation repository aligned to the **official 2026 Microsoft Learn syllabi** for both exams:

- **[AI-103 Study Guide](./ai-103/AI-103_STUDY_GUIDE.md)** — *Developing AI Apps and Agents on Azure* (Microsoft Certified: Azure AI Apps and Agents Developer Associate; replaced AI-102; skills measured as of April 16, 2026).
- **[AI-300 Study Guide](./ai-300/AI-300_STUDY_GUIDE.md)** — *Operationalizing Machine Learning and Generative AI Solutions* (Microsoft Certified: Machine Learning Operations Engineer Associate; replaced DP-100; skills measured as of November 2026).

---

## AI-103 vs AI-300 at a Glance

| Dimension | Exam AI-103 | Exam AI-300 |
| --- | --- | --- |
| **Certification** | Azure AI Apps and Agents Developer Associate | Machine Learning Operations Engineer Associate |
| **Replaces** | AI-102 (retired June 30, 2026) | DP-100 (retired June 1, 2026) |
| **Primary Focus** | Building AI apps, agents, vision, speech, text, and RAG pipelines | Operationalizing ML (MLOps) & GenAI (GenAIOps / AIOps) lifecycles |
| **Core Platform** | Microsoft Foundry (`azure-ai-projects>=2.3.0`), Foundry Tools, AI Search | Azure Machine Learning (`azure-ai-ml`), Microsoft Foundry, MLflow, Bicep, GitHub Actions |
| **Assumed Skills** | Python application development & Azure AI concepts | Data science + Python + entry-level DevOps (GitHub Actions, Bicep, Azure CLI) |
| **Passing Score** | 700 / 1000 (annual free online renewal on Microsoft Learn) | 700 / 1000 (annual free online renewal on Microsoft Learn) |
| **Pathway** | Prerequisite for Multi-Agent AI Solutions Expert (AI-500) | Complementary operational track to AI-103 |

### Domain Weight Comparison

| Exam AI-103 Domains | Weight | Exam AI-300 Domains | Weight |
| --- | --- | --- | --- |
| Plan and manage an Azure AI solution | 25–30% | Design and implement an MLOps infrastructure | 15–20% |
| Implement generative AI and agentic solutions | 30–35% | Implement machine learning model lifecycle and operations | 25–30% |
| Implement computer vision solutions | 10–15% | Design and implement a GenAIOps infrastructure | 20–25% |
| Implement text analysis solutions | 10–15% | Implement generative AI quality assurance and observability | 10–15% |
| Implement information extraction solutions | 10–15% | Optimize generative AI systems and model performance | 10–15% |

---

## Repository Structure

```text
azure-ai-exam-guides/
├── README.md
├── pyproject.toml
├── .env.example
├── common/
│   ├── runtime.py                              # Dual-mode offline/live switcher
│   └── mock_foundry.py                         # Deterministic 2026 Foundry v2 & CU mocks
├── ai-103/
│   ├── AI-103_STUDY_GUIDE.md                   # Complete guide + 23 practice Qs & rationales
│   ├── infra/
│   │   └── foundry_ai103.bicep                 # Foundry account, project & deployment IaC
│   └── labs/
│       ├── lab01_foundry_setup_and_security.py
│       ├── lab02_foundry_agents_and_rag.py
│       ├── lab03_multimodal_vision_safety.py
│       ├── lab04_text_and_speech_pipelines.py
│       └── lab05_info_extraction_and_search.py
├── ai-300/
│   ├── AI-300_STUDY_GUIDE.md                   # Complete guide + 23 practice Qs & rationales
│   ├── infra/
│   │   ├── aml_mlops.bicep                     # Azure ML workspace + VNet/dependencies IaC
│   │   ├── foundry_genaiops.bicep              # Foundry GenAIOps + capability host + RBAC
│   │   └── github_actions_aiops.yml            # OIDC CI/CD + eval gate + blue/green rollout
│   └── labs/
│       ├── lab01_mlops_workspace_and_assets.py
│       ├── lab02_ml_lifecycle_mlflow_drift.py
│       ├── lab03_genaiops_foundry_deployments.py
│       ├── lab04_genai_eval_and_observability.py
│       └── lab05_rag_optimization_and_finetuning.py
└── tests/
    ├── test_ai103_labs.py
    ├── test_ai300_labs.py
    └── test_infra_and_guides.py
```

---

## Quickstart

### 1. Run Any Lab Offline (Zero Azure Credentials Required)

Every lab runs immediately out of the box using real local libraries (`scikit-learn`, `mlflow`, `numpy`, `pydantic`, `opentelemetry-api`, `pillow`) plus deterministic offline adapters mirroring the 2026 Microsoft Foundry v2 SDK:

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
```

### 2. Optional: Switch to Live Azure Mode

To run the labs against real Microsoft Foundry and Azure ML endpoints:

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
ruff check common ai-103/labs ai-300/labs tests
```
