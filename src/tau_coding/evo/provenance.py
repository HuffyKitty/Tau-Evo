"""Freeze solver implementation, manifest and scorer image across experiment arms."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from typing import Any

from tau_coding.evo.models import digest
from tau_coding.evo.store import atomic_write
from tau_coding.evo.swe import command


def solver_digest() -> str:
    source = Path(__file__).resolve().parents[2]
    parts: dict[str, str] = {}
    for package in ("tau_ai", "tau_agent", "tau_coding"):
        for path in sorted((source / package).rglob("*.py")):
            if path.parent.name == "evo" and path.name not in {
                "runner.py",
                "selection.py",
                "models.py",
                "evidence.py",
            }:
                continue
            parts[path.relative_to(source).as_posix()] = ast.dump(
                ast.parse(path.read_text("utf-8"))
            )
    # Controller/reporting changes do not alter the solver. Freeze the actual
    # adapter and the CLI's provider construction used by benchmark runs.
    for filename, name in (("experiment.py", "solve_task"), ("swe.py", "TaskContainer")):
        tree = ast.parse((Path(__file__).parent / filename).read_text("utf-8"))
        node = next(node for node in tree.body if getattr(node, "name", None) == name)
        parts[filename + ":" + name] = ast.dump(node)
    cli = ast.parse((Path(__file__).parent / "benchmark_cli.py").read_text("utf-8"))
    provider_setup = next(node for node in cli.body if getattr(node, "name", None) == "run")
    parts["benchmark_cli.py:run"] = ast.dump(provider_setup)
    return digest(json.dumps(parts, sort_keys=True))


def controller_digest() -> str:
    """Freeze batch scheduling, including the invalid-execution policy."""

    tree = ast.parse((Path(__file__).parent / "experiment.py").read_text("utf-8"))
    node = next(node for node in tree.body if getattr(node, "name", None) == "run_stream")
    return digest(ast.dump(node))


def verify_lineage(root: Path, config: dict[str, Any]) -> dict[str, Any] | None:
    """Verify immutable solver artifacts reused by an explicitly amended experiment."""

    path = root / "lineage.json"
    if not path.exists():
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != config.get("lineage_sha256"):
        raise ValueError("Inherited artifact manifest differs from the frozen experiment")
    lineage = json.loads(raw)
    if lineage["new_experiment_id"] != config["experiment_id"]:
        raise ValueError("Inherited artifact manifest belongs to another experiment")
    root_resolved = root.resolve()
    for relative, expected in lineage["inherited_files"].items():
        inherited = (root / relative).resolve()
        if not inherited.is_relative_to(root_resolved) or not inherited.is_file():
            raise ValueError("Inherited artifact path is missing or outside the experiment")
        if hashlib.sha256(inherited.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Inherited solver artifact changed: {relative}")
    return {
        "parent_experiment_id": lineage["parent_experiment_id"],
        "parent_protocol_sha256": lineage["parent_protocol_sha256"],
        "inherited_file_count": len(lineage["inherited_files"]),
    }


async def freeze_protocol(root: Path) -> None:
    code, output = await command(
        ["docker", "image", "inspect", "tau-evo-grader:5.0.2", "--format", "{{.Id}}"]
    )
    if code:
        raise RuntimeError("Build the Linux grader image first; see the SWE-bench guide")
    value = {
        "grader_image_id": output.strip(),
        "swebench": "5.0.2",
        "solver_sha256": solver_digest(),
        "controller_sha256": controller_digest(),
        "manifest_sha256": digest((root / "experiment.json").read_text("utf-8")),
        "learning_sha256": digest(
            ast.dump(ast.parse((Path(__file__).parent / "learning.py").read_text("utf-8")))
        ),
    }
    pin = root / "protocol.json"
    if pin.exists():
        if json.loads(pin.read_text("utf-8")) != value:
            raise ValueError("Solver, grader or manifest changed during the frozen experiment")
    else:
        atomic_write(pin, json.dumps(value, indent=2))
