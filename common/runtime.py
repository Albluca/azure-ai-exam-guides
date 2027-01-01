"""Dual-mode execution switcher (offline simulator vs live Azure SDKs)."""

from __future__ import annotations

import importlib.util
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class ExecutionContext:
    """Describes whether a lab executes in offline mode or against live Azure."""

    mode: Literal["offline", "live"]
    reason: str
    env: dict[str, str] = field(default_factory=dict)


def _is_placeholder(value: str) -> bool:
    """Return True if a value still contains template placeholders like <YOUR_...>."""
    stripped = value.strip()
    return not stripped or "<YOUR_" in stripped.upper() or stripped.startswith("your_")


def get_execution_mode(
    required_env_vars: Sequence[str],
    required_modules: Sequence[str] | None = None,
) -> ExecutionContext:
    """Select 'live' only when all env vars and optional SDK modules are ready.

    Otherwise returns 'offline' with an explanatory message so every lab works
    out of the box with zero Azure credentials.
    """
    env_snapshot = {name: os.environ.get(name, "").strip() for name in required_env_vars}
    missing_env = [name for name, val in env_snapshot.items() if _is_placeholder(val)]
    if missing_env:
        return ExecutionContext(
            mode="offline",
            reason=f"Missing or placeholder env vars: {', '.join(missing_env)}",
            env=env_snapshot,
        )

    missing_modules: list[str] = []
    for module_name in required_modules or ():
        if importlib.util.find_spec(module_name) is None:
            missing_modules.append(module_name)

    if missing_modules:
        return ExecutionContext(
            mode="offline",
            reason=f"Azure SDK modules not installed: {', '.join(missing_modules)}",
            env=env_snapshot,
        )

    return ExecutionContext(
        mode="live",
        reason="All required Azure environment variables and SDK packages detected.",
        env=env_snapshot,
    )


def print_lab_header(exam: str, domain: str, title: str, ctx: ExecutionContext) -> None:
    """Print a concise, consistent header for terminal lab runs."""
    line = "=" * 78
    print(line)
    print(f"{exam} | {domain}")
    print(f"Lab:  {title}")
    print(f"Mode: {ctx.mode.upper()} ({ctx.reason})")
    print(line)
