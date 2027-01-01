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


def test_zero_hardcoded_secrets_across_repo() -> None:
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file() or any(part in {".git", "artifacts", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.suffix not in {".py", ".md", ".bicep", ".yml", ".yaml", ".toml", ".example"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"Potential secret pattern found in {path}"


def test_study_guides_have_all_domains_23_questions_and_valid_links() -> None:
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
        ),
    ]

    link_re = re.compile(r"\]\(\./([^)#]+)\)")
    question_re = re.compile(r"^\*\*Q(\d+)\.\*\*", re.MULTILINE)

    for guide_path, expected_domains in checks:
        content = guide_path.read_text(encoding="utf-8")
        for domain in expected_domains:
            assert domain in content, f"Missing '{domain}' in {guide_path}"
        q_nums = [int(n) for n in question_re.findall(content)]
        assert len(q_nums) == 23, f"Expected 23 practice questions in {guide_path}, got {len(q_nums)}"
        assert q_nums == list(range(1, 24))
        for rel_target in link_re.findall(content):
            resolved = guide_path.parent / rel_target
            assert resolved.exists(), f"Broken link '{rel_target}' in {guide_path}"
