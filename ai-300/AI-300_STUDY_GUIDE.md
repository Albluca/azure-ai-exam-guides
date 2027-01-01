# Exam AI-300 Complete Study Guide: Operationalizing Machine Learning and Generative AI Solutions

> **Certification:** Microsoft Certified: Machine Learning Operations Engineer Associate  
> **Syllabus Version:** Official Microsoft Learn Skills Measured (updated November 2026)  
> **Replaces:** Exam DP-100 (retired June 1, 2026)  
> **Passing Score:** **700 / 1000** · **Renewal:** Free annual online assessment on Microsoft Learn  
> **Core Stack:** Azure Machine Learning · Microsoft Foundry · MLflow · GitHub Actions · Bicep · Azure CLI

---

## Exam Blueprint & Companion Labs

| Domain | Weight | Runnable Lab & IaC | Practice Qs |
| --- | --- | --- | --- |
| **1. Design and implement an MLOps infrastructure** | **15–20%** | [`labs/lab01_mlops_workspace_and_assets.py`](./labs/lab01_mlops_workspace_and_assets.py) · [`infra/aml_mlops.bicep`](./infra/aml_mlops.bicep) · [`infra/github_actions_aiops.yml`](./infra/github_actions_aiops.yml) | Q1–Q4 |
| **2. Implement machine learning model lifecycle and operations** | **25–30%** | [`labs/lab02_ml_lifecycle_mlflow_drift.py`](./labs/lab02_ml_lifecycle_mlflow_drift.py) | Q5–Q10 |
| **3. Design and implement a GenAIOps infrastructure** | **20–25%** | [`labs/lab03_genaiops_foundry_deployments.py`](./labs/lab03_genaiops_foundry_deployments.py) · [`infra/foundry_genaiops.bicep`](./infra/foundry_genaiops.bicep) | Q11–Q15 |
| **4. Implement generative AI quality assurance and observability** | **10–15%** | [`labs/lab04_genai_eval_and_observability.py`](./labs/lab04_genai_eval_and_observability.py) | Q16–Q19 |
| **5. Optimize generative AI systems and model performance** | **10–15%** | [`labs/lab05_rag_optimization_and_finetuning.py`](./labs/lab05_rag_optimization_and_finetuning.py) | Q20–Q23 |

---

## End-to-End AIOps (MLOps + GenAIOps) Lifecycle

```mermaid
flowchart TB
    Git["GitHub Repo + OIDC Auth<br/>(Code, .prompty, Bicep, AML YAML)"] --> CI["GitHub Actions CI/CD<br/>Lint + Unit Tests + Eval Quality Gate"]
    CI --> IaC["Bicep + Azure CLI<br/>what-if & Deploy"]

    subgraph MLOps["Traditional MLOps (Azure ML)"]
      WS["AML Workspace + Registry<br/>(Data, Docker Envs, Components)"] --> Train["Pipelines / AutoML / Sweeps<br/>+ MLflow Tracking"]
      Train --> MLDeploy["Managed Online / Batch Endpoints<br/>Blue/Green Rollout + Rollback"]
      MLDeploy --> Drift["Data Drift (PSI / KS)<br/>+ Retrain Trigger"]
    end

    subgraph GenAIOps["GenAIOps (Microsoft Foundry)"]
      Foundry["Foundry Resource / Project / Capability Host<br/>(RBAC Split + Private Link)"] --> GenDeploy["MaaS / Managed Compute / PTU<br/>+ .prompty Versioning"]
      GenDeploy --> Eval["azure-ai-evaluation + Safety<br/>+ Adversarial Simulator"]
      Eval --> Opt["RAG Tuning (Hybrid RRF)<br/>+ SFT / LoRA / DPO Fine-Tuning"]
    end

    IaC --> WS
    IaC --> Foundry
    Drift --> Train
    Eval --> Obs["OpenTelemetry & Continuous Monitoring<br/>TTFT / TPOT / Tokens / Cost"]
```

---

## Domain 1: Design and implement an MLOps infrastructure (15–20%)

### Key Concepts

1. **Azure ML Workspace & Core Dependencies**
   - Every workspace links four backing resources (see [`infra/aml_mlops.bicep`](./infra/aml_mlops.bicep)): **Storage Account**, **Key Vault** (RBAC-enabled), **Application Insights**, and **Azure Container Registry (ACR)** (`adminUserEnabled: false` to enforce `AcrPull` RBAC).
   - **Network Isolation:** Set `publicNetworkAccess: 'Disabled'` and configure **Managed Network (`AllowOnlyApprovedOutbound`)** plus Private Endpoints.

2. **Compute Target Selection**

| Compute Target | Use Case | Auto-Scales to 0? |
| --- | --- | --- |
| **ComputeInstance** | Single-user notebook dev / Jupyter / VS Code | No (use idle shutdown timer) |
| **AmlCompute** | Multi-node training jobs, pipelines, sweeps | Yes (`min_instances: 0`) |
| **Serverless Compute** | Managed per-job execution without managing clusters | Automatic per job |
| **Attached / Spark** | External AKS/VMs or distributed PySpark preprocessing | Depends on target |

3. **Workspace Assets & Cross-Workspace Sharing**
   - **Data Assets:** `uri_file` (single file), `uri_folder` (directory of files/images), **`mltable`** (schema + transformations for AutoML & tabular jobs).
   - **Environment Categories (Exam Favorite!):**
     - *Curated:* Prebuilt Microsoft-maintained environments for standard frameworks.
     - *Base image + Conda YAML:* Add Python packages onto an existing image.
     - ***Custom Docker Build Context:*** Supply your own `Dockerfile` build context; you control every system/Python package while Azure ML delegates image materialization to ACR.
   - **Components & Registries:** Package reusable training/prep steps as versioned `CommandComponent` YAML files and publish assets to an **Azure ML Registry** to share across dev/staging/prod workspaces and regions.

4. **IaC & GitHub Actions CI/CD**
   - Authenticate GitHub Actions keylessly via **OpenID Connect (OIDC)** (`permissions: id-token: write` + `azure/login@v2` with federated credentials — never long-lived client secrets).
   - Validate templates via `az deployment group what-if` before running `az deployment group create`.

### Runnable Code Walkthrough
Run [`labs/lab01_mlops_workspace_and_assets.py`](./labs/lab01_mlops_workspace_and_assets.py) to generate valid Azure ML CLI v2 YAML specs for data assets, custom Docker environments, `CommandComponent`s, and cross-workspace Registry manifests. Pair with [`infra/aml_mlops.bicep`](./infra/aml_mlops.bicep) and [`infra/github_actions_aiops.yml`](./infra/github_actions_aiops.yml).

---

## Domain 2: Implement machine learning model lifecycle and operations (25–30%)

*Highest-weighted domain on AI-300!*

### Key Concepts

1. **Experiment Tracking, AutoML, Sweeps & Distributed Training**
   - **MLflow** tracks parameters, metrics, tags, artifacts, model signatures, and **feature retrieval specifications** (`feature_retrieval_spec.json`).
   - **Hyperparameter Sweeps:** Grid (exhaustive small space), Random (continuous/large), Bayesian (smart sequential). Apply early-termination policies:
     - **Bandit:** Cancels runs whose primary metric lags the best run beyond `slack_factor` / `slack_amount`.
     - **Median Stopping:** Cancels runs below the running median of completed runs at the same step.
     - **Truncation Selection:** Cancels the bottom X% of runs at each evaluation interval.
   - **Distributed Training:** Use **PyTorch DDP** (data parallelism via `torchrun`/NCCL) or **MPI/Horovod** / **DeepSpeed** across multi-GPU `AmlCompute` clusters.

2. **Responsible AI & Model Registration**
   - Evaluate candidate models across **subgroup slices** (error analysis, demographic parity gap, feature importance / SHAP) before promoting in the **Model Registry** (`stage` / `version` / archive superseded models).

3. **Production Deployment: Online vs Batch Endpoints**

| Endpoint Type | Pattern | Traffic Shifting | Best For |
| --- | --- | --- | --- |
| **Managed Online Endpoint** | Real-time HTTPS sync scoring | Native **Blue/Green** (`--traffic "blue=90 green=10"`) | Sub-second interactive inference |
| **Batch Endpoint** | Async mini-batch scoring on folders/datasets | Default deployment selection | Nightly scoring of millions of rows |

4. **Data Drift Monitoring & Retrain Triggers**
   - **PSI (Population Stability Index):** `< 0.1` stable · `0.1–0.2` moderate shift · **`>= 0.2` high drift → trigger retraining alert**.
   - **KS Statistic (Kolmogorov-Smirnov):** Measures max vertical gap between reference and production CDFs (`max |CDF_ref - CDF_cur|`).

### Runnable Code Walkthrough
Run [`labs/lab02_ml_lifecycle_mlflow_drift.py`](./labs/lab02_ml_lifecycle_mlflow_drift.py) — executes **real `scikit-learn` training** and **real `mlflow` run logging** locally (`mlruns/`), Bandit early-stopping simulation, RAI slice parity check, blue/green progressive rollout with automatic rollback on error spike, and PSI/KS drift alerts.

---

## Domain 3: Design and implement a GenAIOps infrastructure (20–25%)

### Key Concepts

1. **Provisioning Roles vs Runtime Roles (Exam Favorite!)**
   - When deploying Foundry resources with **Agent capability hosts** (`Microsoft.CognitiveServices/accounts/projects/capabilityHosts`):
     - **Deployment Caller (Provisioning Time)** needs `Storage Blob Data Contributor` and `Cosmos DB Operator` on referenced customer-owned accounts — otherwise deployment fails mid-flight.
     - **Project Managed Identity (Runtime)** separately needs data-plane roles like `Azure AI User` to read/write during inference (see [`infra/foundry_genaiops.bicep`](./infra/foundry_genaiops.bicep)).

2. **Foundation Model Hosting Options**

| Option | Billing | Custom Weights? | Predictable p99 Latency? |
| --- | --- | --- | --- |
| **Serverless API (MaaS / PAYG)** | Per token | No (hosted catalog models) | Shared best-effort |
| **Managed Compute (Online Endpoint)** | Per GPU/VM hour | Yes (open weights / custom adapters) | Yes (dedicated VMs) |
| **Provisioned Throughput Units (PTU)** | Reserved capacity/hr | No (reserved Foundry model) | Yes (guaranteed capacity) |

3. **Model Lifecycle & Retirement Management**
   - Bicep deployments fail with `ServiceModelDeprecating` when referencing retiring model versions. Check availability via:
     ```bash
     az cognitiveservices model list --location eastus2 --query "[?model.lifecycleStatus=='GenerallyAvailable']"
     ```
   - Maintain blue/green deployment pairs so traffic shifts smoothly off deprecating versions.

4. **Git-Controlled Prompt Versioning (`.prompty`)**
   - Store system/user prompt templates alongside YAML frontmatter (`model`, `temperature`, `version`) in Git. Compare variants on evaluation datasets in PRs before promoting.

### Runnable Code Walkthrough
Run [`labs/lab03_genaiops_foundry_deployments.py`](./labs/lab03_genaiops_foundry_deployments.py) to compare PAYG vs Managed Compute vs PTU break-even cost, detect `Deprecating`/`Retired` deployments, compare `.prompty` variants against a groundedness gate, and emit formatted `.prompty` output.

---

## Domain 4: Implement generative AI quality assurance and observability (10–15%)

### Key Concepts

1. **Azure AI Evaluation SDK (`azure-ai-evaluation>=1.18.0`)**
   - **Test Datasets & Column Mapping:** Feed `.jsonl` datasets into `evaluate()` with `${data.*}` / `${outputs.*}` mappings:
     ```python
     from azure.ai.evaluation import evaluate, GroundednessEvaluator, RelevanceEvaluator, F1ScoreEvaluator

     result = evaluate(
         data="eval_dataset.jsonl",
         evaluators={"groundedness": groundedness_eval, "relevance": relevance_eval, "f1": F1ScoreEvaluator()},
         evaluator_config={
             "groundedness": {"column_mapping": {"context": "${data.context}", "response": "${data.response}"}}
         },
         output_path="./evaluation_results.json",
     )
     ```
   - **Built-in Evaluator Categories:**
     - *AI-Assisted Quality (1–5 scale):* `GroundednessEvaluator`, `RelevanceEvaluator`, `CoherenceEvaluator`, `FluencyEvaluator`, `SimilarityEvaluator`, `RetrievalEvaluator`.
     - *Mathematical NLP:* `F1ScoreEvaluator`, `RougeScoreEvaluator`, `BleuScoreEvaluator`, `GleuScoreEvaluator`, `MeteorScoreEvaluator`.
     - *Risk & Safety:* `ViolenceEvaluator`, `SexualEvaluator`, `SelfHarmEvaluator`, `HateUnfairnessEvaluator`, `IndirectAttackEvaluator`, `ProtectedMaterialEvaluator`.
     - *Composite:* `QAEvaluator`, `ContentSafetyEvaluator`.
   - **Custom Evaluators:** Code-based Python callables or prompt-based evaluators for domain rules (blocklists, JSON compliance, max length).
   - **Simulators:** `Simulator` (synthetic multi-turn chats) and `AdversarialSimulator` (jailbreaks & indirect prompt injection red-teaming).

2. **Observability & Cost Metrics**
   - Track **TTFT** (*Time to First Token* — responsiveness), **TPOT** (*Time Per Output Token* — streaming speed), **throughput (tok/s)**, **error rates**, **safety trigger counts**, and **per-request USD token cost** via OpenTelemetry + Foundry Continuous Monitoring / Application Insights.

### Runnable Code Walkthrough
Run [`labs/lab04_genai_eval_and_observability.py`](./labs/lab04_genai_eval_and_observability.py) to evaluate a JSONL test suite with `${data.*}` mapping, built-in quality/safety + custom evaluators, adversarial injection checks, and OpenTelemetry TTFT/TPOT/cost telemetry.

---

## Domain 5: Optimize generative AI systems and model performance (10–15%)

### Key Concepts

1. **RAG Performance & Accuracy Tuning**
   - Systematically tune **chunk size & overlap**, **similarity thresholds**, **embedding model choice** (domain-fine-tuned embeddings vs general `text-embedding-3-large`), and **hybrid retrieval** (BM25 + dense vector + RRF + semantic reranking).
   - Measure retrieval changes quantitatively using:
     - **Recall@k:** Did the right source appear anywhere in the top `k` results?
     - **MRR (Mean Reciprocal Rank):** $\frac{1}{|Q|} \sum \frac{1}{\text{rank}_i}$ — rewards placing the right doc first.
     - **NDCG@k:** Discounts relevant documents logarithmically by rank position.
   - Validate winning configurations with **A/B testing** before full rollout.

2. **Fine-Tuning, Synthetic Data & Model Customization**
   - **Decision Order:** *Prompt Engineering → RAG → Fine-Tuning (SFT/LoRA) → Preference Alignment (DPO)*.
   - **SFT (Supervised Fine-Tuning):** Chat JSONL (`{"messages": [system, user, assistant]}`) for strict output formats, tone, or compact SLM distillation.
   - **LoRA / QLoRA:** Parameter-efficient adapters drastically cutting GPU memory & training cost on open-weight models.
   - **DPO (Direct Preference Optimization):** Aligns tone/safety/preference directly from `(input, preferred_output, non_preferred_output)` pairs **without training a separate reward model**.
   - **Synthetic Data Generation:** Use a frontier teacher model to generate training/eval data, then **deduplicate, filter low-quality/short outputs, and validate JSONL schemas** before fine-tuning.

### Runnable Code Walkthrough
Run [`labs/lab05_rag_optimization_and_finetuning.py`](./labs/lab05_rag_optimization_and_finetuning.py) to execute a runnable **RAG Optimization Grid** (chunk sizes × `bm25`/`dense`/`hybrid_rrf`) scored on Recall@2, MRR, and NDCG@2, plus a deduplicating **SFT & DPO synthetic dataset validator**.

---

## Practice Exam Questions (23 Scenario-Based Questions with Rationales)

### Domain 1: Design and implement an MLOps infrastructure (Q1–Q4)

**Q1.** A team must build an Azure ML training environment from their own `Dockerfile` build context, taking full responsibility for installing every system and Python package while letting Azure ML build the image remotely. Which environment category fits?  
A. Curated environment  
B. Base image + Conda YAML  
C. Custom Docker build context environment  
D. Serverless Compute default image  
- **Correct Answer: C.** *Rationale:* A custom Docker build context (`build.path` + `dockerfile_path`) lets the team control every package while delegating remote image materialization to Azure ML / ACR.

**Q2.** Three regional Azure ML workspaces (`dev`, `staging`, `prod`) must share the exact same versioned preprocessing component and model artifact without copying files manually. What should you deploy?  
A. Separate local `mlruns/` folders on each laptop  
B. An **Azure ML Registry** replicated across target regions  
C. Public Blob containers with anonymous read  
D. One shared ComputeInstance  
- **Correct Answer: B.** *Rationale:* Azure ML Registries provide governed, versioned cross-workspace sharing and multi-region replication for models, components, and environments.

**Q3.** Your GitHub Actions workflow needs to run `az deployment group create` against Azure without storing long-lived client secrets or passwords in GitHub Secrets. What should you configure?  
A. Hardcode a service principal password in YAML  
B. Configure **OpenID Connect (OIDC)** federated credentials with `permissions: id-token: write` and `azure/login@v2`  
C. Email a token to the runner nightly  
D. Enable `adminUserEnabled: true` on ACR  
- **Correct Answer: B.** *Rationale:* GitHub OIDC exchanges short-lived federated tokens with Microsoft Entra ID, eliminating static credential rotation risks.

**Q4.** A data science team runs training jobs only twice a day for 20 minutes on GPUs. Which compute setting minimizes idle cost?  
A. `ComputeInstance` running 24/7  
B. `AmlCompute` cluster with `min_instances: 0` (or Serverless Compute)  
C. Always-on 8-node AKS cluster  
D. Reserved PTU endpoint  
- **Correct Answer: B.** *Rationale:* Setting `min_instances: 0` on `AmlCompute` (or using Serverless Compute) scales nodes down completely between jobs so you pay nothing when idle.

---

### Domain 2: Implement machine learning model lifecycle and operations (Q5–Q10)

**Q5.** You run a 40-trial hyperparameter sweep and want to automatically cancel underperforming runs whose F1 lags the current best run by more than 10%. Which early-termination policy should you configure?  
A. Bandit policy with slack factor `0.1`  
B. Grid exhaustive policy  
C. Disable early termination  
D. Manual SSH kill script  
- **Correct Answer: A.** *Rationale:* Bandit policy stops runs whose primary metric falls outside the best run's slack factor/amount, saving significant GPU cost.

**Q6.** A fraud classifier registered in Azure ML requires the exact online feature lookup metadata to travel alongside the trained weights for inference. What should you package with the MLflow model artifact?  
A. A screenshot of the training notebook  
B. A **feature retrieval specification** (`feature_retrieval_spec`) packaged with the model artifact  
C. The raw uncleaned training CSV  
D. The GitHub Actions workflow YAML  
- **Correct Answer: B.** *Rationale:* AI-300 explicitly covers packaging a feature retrieval specification with the registered MLflow model artifact.

**Q7.** You need to deploy a new `green` model version to an existing Managed Online Endpoint serving `blue` with 100% traffic, starting with a 10% canary test and zero downtime. Which Azure CLI command works?  
A. `az ml online-endpoint delete` followed by recreate  
B. `az ml online-endpoint update --name <ep> --traffic "blue=90 green=10"`  
C. `az ml batch-endpoint invoke`  
D. `az group delete`  
- **Correct Answer: B.** *Rationale:* Managed Online Endpoints support native zero-downtime progressive traffic shifting via `--traffic`.

**Q8.** During the 10% canary rollout, `green`'s 5xx error rate jumps to 4.5% (SLA threshold 2%). What is the safest immediate action?  
A. Promote `green` to 100% to gather more logs  
B. Automatically roll traffic back to `blue=100 green=0` and inspect deployment logs/traces  
C. Delete the model registry  
D. Increase replica count on `green`  
- **Correct Answer: B.** *Rationale:* Blue/green progressive rollouts enable instant rollback to the known-good `blue` deployment whenever canary metrics breach SLOs.

**Q9.** Production monitoring shows a key input feature's **PSI = 0.28** compared to the training baseline. What does this indicate and what should happen?  
A. Negligible drift; ignore  
B. Significant covariate/data drift (`PSI >= 0.2`); fire an alert and trigger investigation or automated retraining pipeline  
C. Perfect model calibration  
D. Low GPU utilization  
- **Correct Answer: B.** *Rationale:* Industry and MLOps thresholds interpret `PSI < 0.1` as stable, `0.1–0.2` as moderate, and `>= 0.2` as major drift warranting retraining alerts.

**Q10.** When must you choose a **Batch Endpoint** over a Managed Online Endpoint?  
A. Sub-100 ms single-request fraud authorization during checkout  
B. Nightly asynchronous scoring of 10 million customer records written to Blob Storage  
C. Streaming conversational chat  
D. Real-time voice agent turn-taking  
- **Correct Answer: B.** *Rationale:* Batch endpoints scale out compute for asynchronous, high-throughput scoring over large datasets where real-time HTTP latency is unnecessary.

---

### Domain 3: Design and implement a GenAIOps infrastructure (Q11–Q15)

**Q11.** Your Bicep deployment configuring Foundry Agent capability settings with customer-owned Storage and Cosmos DB fails partway through with a permissions error, even though the deployment principal is allowed to create Cognitive Services accounts. What is missing?  
A. The deployment caller needs `Storage Blob Data Contributor` on the Storage account and `Cosmos DB Operator` on the Cosmos DB account **before** deployment  
B. The caller needs `Global Reader` only  
C. You must disable RBAC on Key Vault  
D. You must set `publicNetworkAccess: Enabled`  
- **Correct Answer: A.** *Rationale:* Official Microsoft Learn Foundry Bicep docs explicitly separate provisioning caller roles (Storage Blob Data Contributor + Cosmos DB Operator) from runtime project managed identity roles.

**Q12.** Your GenAI app handles steady traffic of 450 requests/min (~1,600 total tokens/req) with a strict p99 latency SLA that shared PAYG endpoints occasionally miss during business hours. Which deployment model fits best?  
A. Serverless API (PAYG)  
B. **Provisioned Throughput Units (PTUs)**  
C. Batch Endpoint  
D. Single ComputeInstance  
- **Correct Answer: B.** *Rationale:* High sustained volume paired with strict p99 latency SLAs is the textbook fit for reserved PTUs.

**Q13.** A CI/CD Bicep deployment fails with `ServiceModelDeprecating`. What caused it and how do you resolve it?  
A. The resource group name has hyphens  
B. The Bicep template references a retiring/deprecated model version; update to a `GenerallyAvailable` version discovered via `az cognitiveservices model list`  
C. GitHub Actions ran out of storage  
D. OIDC tokens expired after 5 seconds  
- **Correct Answer: B.** *Rationale:* Pinning deprecated model versions triggers `ServiceModelDeprecating`; query lifecycle status and migrate deployment definitions to GA versions.

**Q14.** You must host a custom-trained open-weight 14B model with proprietary merged LoRA weights inside Azure. Which hosting option supports custom model weights?  
A. Managed Compute (dedicated GPU Online Endpoint)  
B. Serverless API (MaaS)  
C. Standard Translator  
D. PTU reserved GPT deployment  
- **Correct Answer: A.** *Rationale:* Serverless MaaS and PTUs host catalog models; custom open-weight artifacts require Managed Compute with dedicated GPU SKUs.

**Q15.** How should a team version prompts, compare prompt variants, and gate merges to `main`?  
A. Edit prompts directly inside the production portal with no history  
B. Store `.prompty` files (YAML frontmatter + templates) in Git and run automated variant evaluation in GitHub Actions PR checks  
C. Paste prompts into Slack threads  
D. Hardcode prompts inside Bicep outputs  
- **Correct Answer: B.** *Rationale:* Git-versioned `.prompty` files bring diffing, code review, reproducibility, and automated evaluation gates to prompt engineering.

---

### Domain 4: Implement generative AI quality assurance and observability (Q16–Q19)

**Q16.** Your RAG chatbot sounds eloquent and fluent, **yet it invents policy numbers absent from the retrieved context**. Which evaluator specifically detects this defect?  
A. `FluencyEvaluator`  
B. `GroundednessEvaluator`  
C. `BleuScoreEvaluator`  
D. `LatencyEvaluator`  
- **Correct Answer: B.** *Rationale:* Groundedness measures whether claims in the generated response are factually supported by the retrieved context; fluency only measures grammar/readability.

**Q17.** In `azure.ai.evaluation.evaluate()`, your JSONL file stores user questions under key `user_question` instead of `query`. How do you connect it cleanly without rewriting the dataset?  
A. Rename every file in Blob Storage manually  
B. Configure `evaluator_config` with `"column_mapping": {"query": "${data.user_question}"}`  
C. Pass `skip_validation=True`  
D. Convert the JSONL into a PNG  
- **Correct Answer: B.** *Rationale:* `column_mapping` with `${data.<col>}` and `${outputs.<col>}` binds arbitrary dataset/application schemas to built-in and custom evaluators.

**Q18.** Before launching an enterprise agent, your security team wants automated red-teaming that simulates jailbreaks and indirect prompt injection attempts against your live callback function. Which SDK component should you use?  
A. `AdversarialSimulator` in `azure.ai.evaluation.simulator`  
B. `F1ScoreEvaluator`  
C. `ComputeInstance` idle shutdown  
D. `LogisticRegression`  
- **Correct Answer: A.** *Rationale:* `AdversarialSimulator` executes automated adversarial scenarios (jailbreaks, indirect attacks, harmful prompts) against an app callback to produce evaluation datasets.

**Q19.** Users report that streaming chat responses start very quickly, **but subsequent words arrive sluggishly**. Which metric diagnoses the bottleneck?  
A. TTFT (Time to First Token) is high  
B. **TPOT (Time Per Output Token)** is high (or output tokens/sec throughput is low)  
C. Disk IOPS on Key Vault  
D. Total monthly prompt count  
- **Correct Answer: B.** *Rationale:* TTFT measures prefill/startup responsiveness; **TPOT** measures token-by-token generation speed once streaming starts.

---

### Domain 5: Optimize generative AI systems and model performance (Q20–Q23)

**Q20.** You compare two RAG chunking strategies across 200 golden queries. Strategy A retrieves the right doc at rank 2 every time; Strategy B retrieves it at rank 1 half the time and misses it half the time. Which metric differentiates rank-1 vs rank-2 placement (unlike Recall@3)?  
A. Recall@3  
B. **MRR (Mean Reciprocal Rank) or NDCG@k**  
C. Total disk size  
D. Token cost per 1M input tokens  
- **Correct Answer: B.** *Rationale:* Recall@3 is binary (both rank 1 and rank 2 score 1.0); MRR and NDCG@k weight top-rank placement higher.

**Q21.** Legal policies update every week and answers must cite exact clauses from the latest PDF. Which optimization strategy should you prioritize first?  
A. Daily full-parameter fine-tuning  
B. **RAG** with hybrid search, layout-aware chunking, and semantic reranking  
C. DPO without any search index  
D. Random hyperparameter sweep  
- **Correct Answer: B.** *Rationale:* Rapidly changing facts requiring verifiable source citations are best handled by RAG, not baked into model weights.

**Q22.** You already have a good SFT model, and now you want to align its responses using pairs of *preferred* vs *rejected* answers **without training a separate reward model**. Which method fits?  
A. **DPO (Direct Preference Optimization)**  
B. Grid search over chunk sizes  
C. BM25 stemming  
D. Classic K-Means clustering  
- **Correct Answer: A.** *Rationale:* DPO optimizes directly on preference pairs (`preferred_output` vs `non_preferred_output`), removing the complexity of separate reward-model training used in classic RLHF/PPO.

**Q23.** You used a frontier model to generate 5,000 synthetic SFT training examples for a smaller SLM. What critical curation step must run before launching fine-tuning?  
A. Immediately deploy raw synthetic output to 100% production traffic  
B. Deduplicate prompts, filter low-quality/short/policy-violating examples, and validate JSONL chat schema integrity  
C. Remove all system messages  
D. Triple the learning rate  
- **Correct Answer: B.** *Rationale:* Synthetic data quality drives fine-tuned model performance — deduplication, quality/safety filtering, and schema validation prevent garbage-in/garbage-out training runs.
