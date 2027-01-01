"""AI-300 Domain 1 Lab: Design & Implement MLOps Infrastructure (15-20%).

Demonstrates:
  1. Azure ML SDK v2 / CLI v2 workspace, datastore, and compute target selection
     (ComputeInstance vs AmlCompute cluster vs Serverless vs Attached).
  2. Asset specification builders & validators:
       - Data Assets (`uri_file`, `uri_folder`, `mltable`)
       - Environments (Curated vs Conda vs Custom Docker build context)
       - CommandComponent YAML specs
       - Cross-workspace Registry manifest sharing
  3. Dual-mode connection check via `azure.ai.ml.MLClient`.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


def select_compute_target(
    *,
    workload: str,  # "interactive_dev" | "batch_training" | "managed_auto_scale" | "spark"
    needs_gpu: bool = False,
    sensitive_network: bool = True,
) -> dict[str, Any]:
    """Recommend the right Azure ML compute target for an MLOps workload."""
    if workload == "interactive_dev":
        return {
            "type": "ComputeInstance",
            "sku": "Standard_NC4as_T4_v3" if needs_gpu else "Standard_DS3_v2",
            "rationale": "Single-user managed VM for notebooks, Jupyter, and VS Code exploration.",
            "idle_shutdown": "enabled (30m)",
        }
    if workload == "managed_auto_scale":
        return {
            "type": "ServerlessCompute",
            "sku": "auto",
            "rationale": "Zero pre-provisioned cluster management; Azure ML scales VMs per job.",
            "idle_shutdown": "automatic per job",
        }
    if workload == "spark":
        return {
            "type": "SynapseSpark / ServerlessSpark",
            "sku": "Medium",
            "rationale": "Distributed PySpark preprocessing on large tabular datasets.",
            "idle_shutdown": "automatic per job",
        }
    return {
        "type": "AmlCompute",
        "sku": "Standard_NC24ads_A100_v4" if needs_gpu else "Standard_DS4_v2",
        "min_instances": 0,
        "max_instances": 4,
        "vnet_isolation": sensitive_network,
        "rationale": "Auto-scaling training cluster supporting min_instances=0 to save cost.",
    }


def select_environment_category(
    *,
    custom_docker_build_context: bool,
    standard_framework_only: bool,
) -> str:
    """Distinguish Curated, Base Image + Conda, and Custom Docker Build Context."""
    if custom_docker_build_context:
        return "custom_docker_build_context"
    if standard_framework_only:
        return "curated_environment"
    return "base_image_with_conda_yaml"


def build_data_asset_spec(name: str, version: str, asset_type: str, path: str) -> dict[str, Any]:
    """Emit Azure ML CLI v2 YAML-compatible data asset definition."""
    valid_types = {"uri_file", "uri_folder", "mltable"}
    if asset_type not in valid_types:
        raise ValueError(f"asset_type must be one of {sorted(valid_types)}, got '{asset_type}'")
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/data.schema.json",
        "name": name,
        "version": version,
        "type": asset_type,
        "path": path,
        "description": f"Versioned {asset_type} asset registered via GitOps pipeline.",
    }


def build_environment_spec(
    name: str,
    version: str,
    *,
    build_context_dir: str | None = None,
    dockerfile_path: str = "Dockerfile",
    conda_file: str | None = None,
    image: str | None = None,
) -> dict[str, Any]:
    """Emit Azure ML CLI v2 Environment spec (Docker build context OR base image + conda)."""
    if build_context_dir:
        return {
            "$schema": "https://azuremlschemas.azureedge.net/latest/environment.schema.json",
            "name": name,
            "version": version,
            "build": {
                "path": build_context_dir,
                "dockerfile_path": dockerfile_path,
            },
            "description": "Custom Docker build context environment built by Azure ML / ACR.",
        }
    if not image or not conda_file:
        raise ValueError("Provide either build_context_dir OR both image and conda_file.")
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/environment.schema.json",
        "name": name,
        "version": version,
        "image": image,
        "conda_file": conda_file,
    }


def build_command_component_spec(
    name: str,
    version: str,
    environment_ref: str,
) -> dict[str, Any]:
    """Emit a reusable Azure ML pipeline CommandComponent YAML spec."""
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/commandComponent.schema.json",
        "name": name,
        "version": version,
        "display_name": "Train Fraud Classifier",
        "type": "command",
        "inputs": {
            "training_data": {"type": "uri_folder"},
            "learning_rate": {"type": "number", "default": 0.01},
        },
        "outputs": {
            "model_output": {"type": "mlflow_model"},
        },
        "environment": environment_ref,
        "code": "./src",
        "command": (
            "python train.py --data ${{inputs.training_data}} "
            "--lr ${{inputs.learning_rate}} --output ${{outputs.model_output}}"
        ),
    }


def build_registry_share_manifest(registry_name: str, assets: list[dict[str, Any]]) -> dict[str, Any]:
    """Create cross-workspace Registry publication manifest for shared governance."""
    return {
        "registry": registry_name,
        "replication_regions": ["eastus2", "westeurope"],
        "shared_assets": [
            {"name": a["name"], "version": a["version"], "schema": a["$schema"]} for a in assets
        ],
    }


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "AZURE_ML_WORKSPACE"],
        required_modules=["azure.ai.ml", "azure.identity"],
    )
    print_lab_header(
        "AI-300",
        "Domain 1 (15-20%)",
        "MLOps Infrastructure, Assets, Custom Docker Envs & Registries",
        ctx,
    )

    compute = select_compute_target(workload="batch_training", needs_gpu=True)
    env_category = select_environment_category(
        custom_docker_build_context=True,
        standard_framework_only=False,
    )
    data_spec = build_data_asset_spec(
        name="fraud-transactions",
        version="3",
        asset_type="mltable",
        path="azureml://datastores/workspaceblobstore/paths/curated/fraud/v3/",
    )
    env_spec = build_environment_spec(
        name="custom-train-env",
        version="2",
        build_context_dir="./docker/train",
        dockerfile_path="Dockerfile",
    )
    comp_spec = build_command_component_spec(
        name="train_fraud_model",
        version="1.2.0",
        environment_ref="azureml://registries/shared-ml-reg/environments/custom-train-env/versions/2",
    )
    registry = build_registry_share_manifest("shared-ml-reg", [data_spec, env_spec, comp_spec])

    print(f"\n[1] Recommended Compute: {compute['type']} ({compute['sku']})")
    print(f"[2] Environment Category: {env_category}")
    print("\n[3] Generated CommandComponent YAML:\n" + yaml.safe_dump(comp_spec, sort_keys=False))
    print(f"[4] Registry Manifest Assets: {len(registry['shared_assets'])} shared across {registry['replication_regions']}")

    live_status = "skipped (offline mode)"
    if ctx.mode == "live":
        from azure.ai.ml import MLClient
        from azure.identity import DefaultAzureCredential

        ml_client = MLClient(
            credential=DefaultAzureCredential(),
            subscription_id=ctx.env["AZURE_SUBSCRIPTION_ID"],
            resource_group_name=ctx.env["AZURE_RESOURCE_GROUP"],
            workspace_name=ctx.env["AZURE_ML_WORKSPACE"],
        )
        ws = ml_client.workspaces.get(ctx.env["AZURE_ML_WORKSPACE"])
        live_status = f"connected to workspace {ws.name}"

    return {
        "mode": ctx.mode,
        "compute": compute,
        "env_category": env_category,
        "data_spec": data_spec,
        "env_spec": env_spec,
        "comp_spec": comp_spec,
        "registry": registry,
        "live_status": live_status,
    }


if __name__ == "__main__":
    run_lab()
