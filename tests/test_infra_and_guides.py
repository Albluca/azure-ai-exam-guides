"""Validation tests for IaC templates, secret hygiene, and study guide integrity."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
]


def test_github_actions_workflow_is_valid_yaml_with_oidc() -> None:
    wf_path = REPO_ROOT / "ai-300" / "infra" / "github_actions_aiops.yml"
    data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    assert data["permissions"]["id-token"] == "write"
    assert "validate-and-test" in data["jobs"]
    assert "deploy-infra" in data["jobs"]
    assert "progressive-rollout" in data["jobs"]

    wf500_path = REPO_ROOT / "ai-500" / "infra" / "github_actions_ai500_release.yml"
    data500 = yaml.safe_load(wf500_path.read_text(encoding="utf-8"))
    assert data500["permissions"]["id-token"] == "write"
    assert "test-and-eval" in data500["jobs"]
    assert "red-team-gate" in data500["jobs"]
    assert "deploy-dtap" in data500["jobs"]
    assert "canary-rollout" in data500["jobs"]


def test_bicep_templates_declare_expected_resources() -> None:
    ai103_bicep = (REPO_ROOT / "ai-103" / "infra" / "foundry_ai103.bicep").read_text(encoding="utf-8")
    assert "Microsoft.CognitiveServices/accounts@" in ai103_bicep
    assert "Microsoft.CognitiveServices/accounts/projects@" in ai103_bicep
    assert "disableLocalAuth: true" in ai103_bicep

    aml_bicep = (REPO_ROOT / "ai-300" / "infra" / "aml_mlops.bicep").read_text(encoding="utf-8")
    assert "Microsoft.MachineLearningServices/workspaces@" in aml_bicep
    assert "adminUserEnabled: false" in aml_bicep

    genai_bicep = (REPO_ROOT / "ai-300" / "infra" / "foundry_genaiops.bicep").read_text(encoding="utf-8")
    assert "capabilityHosts@" in genai_bicep
    assert "Microsoft.Authorization/roleAssignments@" in genai_bicep

    ai500_bicep = (REPO_ROOT / "ai-500" / "infra" / "multi_agent_platform.bicep").read_text(encoding="utf-8")
    assert "Microsoft.CognitiveServices/accounts/projects@" in ai500_bicep
    assert "Microsoft.KeyVault/vaults@" in ai500_bicep
    assert "Microsoft.DocumentDB/databaseAccounts@" in ai500_bicep
    assert "Microsoft.ApiManagement/service@" in ai500_bicep
    assert "Microsoft.App/containerApps@" in ai500_bicep


def test_zero_hardcoded_secrets_across_repo() -> None:
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file() or any(part in {".git", "artifacts", "mlruns", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.suffix not in {".py", ".md", ".bicep", ".yml", ".yaml", ".toml", ".example"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"Potential secret pattern found in {path}"


def test_study_guides_have_all_domains_questions_and_valid_links() -> None:
    checks = [
        (
            REPO_ROOT / "ai-103" / "AI-103_STUDY_GUIDE.md",
            [
                "Domain 1: Plan and manage an Azure AI solution",
                "Domain 2: Implement generative AI and agentic solutions",
                "Domain 3: Implement computer vision solutions",
                "Domain 4: Implement text analysis solutions",
                "Domain 5: Implement information extraction solutions",
            ],
            23,
        ),
        (
            REPO_ROOT / "ai-300" / "AI-300_STUDY_GUIDE.md",
            [
                "Domain 1: Design and implement an MLOps infrastructure",
                "Domain 2: Implement machine learning model lifecycle and operations",
                "Domain 3: Design and implement a GenAIOps infrastructure",
                "Domain 4: Implement generative AI quality assurance and observability",
                "Domain 5: Optimize generative AI systems and model performance",
            ],
            23,
        ),
        (
            REPO_ROOT / "ai-500" / "AI-500_STUDY_GUIDE.md",
            [
                "Domain 1: Architect multi-agent solutions",
                "Domain 2: Develop multi-agent solutions in Azure",
                "Domain 3: Evaluate, optimize, and monitor multi-agent solutions",
                "Domain 4: Secure, govern, and deploy multi-agent solutions",
            ],
            24,
        ),
    ]

    link_re = re.compile(r"\]\(\./([^)#]+)\)")
    question_re = re.compile(r"^\*\*Q(\d+)\.\*\*", re.MULTILINE)

    for guide_path, expected_domains, expected_count in checks:
        content = guide_path.read_text(encoding="utf-8")
        for domain in expected_domains:
            assert domain in content, f"Missing '{domain}' in {guide_path}"
        q_nums = [int(n) for n in question_re.findall(content)]
        assert len(q_nums) == expected_count, f"Expected {expected_count} practice questions in {guide_path}, got {len(q_nums)}"
        assert q_nums == list(range(1, expected_count + 1))
        for rel_target in link_re.findall(content):
            resolved = guide_path.parent / rel_target
            assert resolved.exists(), f"Broken link '{rel_target}' in {guide_path}"
