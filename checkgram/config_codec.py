"""Bidirectional codec between TOML, typed Config models, and SQLite records."""

from __future__ import annotations

import json
import tomllib
from collections.abc import Mapping, Sequence
from datetime import time
from pathlib import Path
from typing import Any

import tomli_w

from .config import (
    AppConfig,
    CaseConfig,
    Config,
    StepConfig,
    WorkflowConfig,
    load_config,
    parse_config,
)
from .db.models import AppSettings, WorkflowRecord
from .errors import ConfigError


def _format_time(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def step_config_to_dict(step: StepConfig) -> dict[str, Any]:
    """Serialize one validated StepConfig into a TOML/JSON-compatible mapping."""
    result: dict[str, Any] = {"id": step.id, "type": step.type}
    if step.text is not None:
        result["text"] = step.text
    if step.type == "click" and step.button_match != "exact":
        result["button_match"] = step.button_match
    result["timeout"] = step.timeout
    if step.next is not None:
        result["next"] = step.next
    if step.timeout_next is not None:
        result["timeout_next"] = step.timeout_next
    if step.cases:
        result["cases"] = [
            {
                "id": case.id,
                "match": case.match,
                "value": case.value,
                "next": case.next,
            }
            for case in step.cases
        ]
    return result


def workflow_config_to_dict(workflow: WorkflowConfig) -> dict[str, Any]:
    """Serialize one validated WorkflowConfig into a TOML/JSON-compatible mapping."""
    return {
        "id": workflow.id,
        "account": workflow.account_id,
        "target": workflow.target,
        "times": [_format_time(item) for item in workflow.times],
        "steps": [step_config_to_dict(step) for step in workflow.steps],
    }


def workflow_record_to_dict(record: WorkflowRecord) -> dict[str, Any]:
    """Convert a database WorkflowRecord into a config document dict."""
    times = json.loads(record.times_json)
    steps = json.loads(record.steps_json)
    return {
        "id": record.id,
        "account": record.account_id,
        "target": record.target,
        "times": times,
        "steps": steps,
    }


def workflow_record_to_config(
    record: WorkflowRecord,
    *,
    default_timeout: int,
    timezone: str,
) -> WorkflowConfig:
    """Validate and convert one persisted WorkflowRecord into a WorkflowConfig."""
    doc = {
        "app": {"timezone": timezone, "step_timeout": default_timeout},
        "workflows": [workflow_record_to_dict(record)],
    }
    parsed = parse_config(doc)
    return parsed.workflows[0]


def sanitize_step_dict(raw_step: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a step mapping from API payloads before passing to parse_config."""
    cleaned: dict[str, Any] = {}
    for key in ("id", "type", "text", "button_match", "timeout", "next", "timeout_next", "cases"):
        if key not in raw_step:
            continue
        value = raw_step[key]
        if value is None:
            continue
        if key == "cases" and isinstance(value, list):
            if value:
                cleaned[key] = [
                    {
                        "id": c["id"],
                        "match": c["match"],
                        "value": c["value"],
                        "next": c["next"],
                    }
                    if isinstance(c, Mapping)
                    else c
                    for c in value
                ]
        else:
            cleaned[key] = value
    return cleaned


def validate_workflow_draft(
    settings: AppSettings,
    draft: Mapping[str, Any],
    *,
    existing_workflows: Sequence[WorkflowRecord] = (),
    exclude_workflow_id: str | None = None,
) -> WorkflowConfig:
    """Validate one workflow draft against Checkgram's strict config rules."""
    candidate: dict[str, Any] = {
        "id": draft.get("id", ""),
        "account": draft.get("account", draft.get("account_id", "")),
        "target": draft.get("target", ""),
        "times": list(draft.get("times", [])),
        "steps": [
            sanitize_step_dict(step) if isinstance(step, Mapping) else step
            for step in draft.get("steps", [])
        ],
    }
    all_docs = [
        workflow_record_to_dict(item)
        for item in existing_workflows
        if exclude_workflow_id is None or item.id != exclude_workflow_id
    ]
    candidate_index = len(all_docs)
    all_docs.append(candidate)

    document = {
        "app": {"timezone": settings.timezone, "step_timeout": settings.step_timeout},
        "workflows": all_docs,
    }
    try:
        parsed = parse_config(document)
    except ConfigError as exc:
        prefix = f"workflows[{candidate_index}]."
        if exc.path.startswith(prefix):
            raise ConfigError(exc.path[len(prefix) :], exc.message) from exc
        raise
    return parsed.workflows[candidate_index]


def records_to_config(settings: AppSettings, workflows: Sequence[WorkflowRecord]) -> Config:
    """Build a typed Config from SQLite settings and workflows (allows 0 workflows)."""
    if not workflows:
        # Still validate [app] via parse_config.
        parsed_empty = parse_config(
            {
                "app": {"timezone": settings.timezone, "step_timeout": settings.step_timeout},
                "workflows": [],
            }
        )
        return Config(app=parsed_empty.app, workflows=())
    document = {
        "app": {"timezone": settings.timezone, "step_timeout": settings.step_timeout},
        "workflows": [workflow_record_to_dict(item) for item in workflows],
    }
    return parse_config(document)


def dump_config_toml(settings: AppSettings, workflows: Sequence[WorkflowRecord]) -> str:
    """Serialize current database configuration into standard CLI-compatible TOML."""
    config = records_to_config(settings, workflows)
    document = {
        "app": {
            "timezone": config.app.timezone,
            "step_timeout": config.app.step_timeout,
        },
        "workflows": [workflow_config_to_dict(wf) for wf in config.workflows],
    }
    return tomli_w.dumps(document)


def dump_single_workflow_toml(
    settings: AppSettings,
    workflow: WorkflowConfig,
) -> str:
    """Serialize one workflow into a readable TOML snippet."""
    document = {
        "app": {
            "timezone": settings.timezone,
            "step_timeout": settings.step_timeout,
        },
        "workflows": [workflow_config_to_dict(workflow)],
    }
    return tomli_w.dumps(document)


def parse_toml_text(toml_text: str) -> Config:
    """Parse and validate TOML text offline without reading credentials or network."""
    try:
        document = tomllib.loads(toml_text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError("config", f"invalid TOML: {exc}") from exc
    return parse_config(document)


def load_toml_file(path: Path) -> Config:
    """Delegate file loading to the canonical loader."""
    return load_config(path)


def app_config_from_settings(settings: AppSettings) -> AppConfig:
    return AppConfig(timezone=settings.timezone, step_timeout=settings.step_timeout)


def step_dict_to_config(step: Mapping[str, Any], default_timeout: int) -> StepConfig:
    """Helper used only after validation."""
    cases = tuple(
        CaseConfig(
            id=str(c["id"]),
            match=str(c["match"]),
            value=str(c["value"]),
            next=str(c["next"]),
        )
        for c in step.get("cases", [])
    )
    return StepConfig(
        id=str(step["id"]),
        type=str(step["type"]),
        text=str(step["text"]) if step.get("text") is not None else None,
        button_match=str(step.get("button_match", "exact")),
        timeout=int(step.get("timeout", default_timeout)),
        next=str(step["next"]) if step.get("next") is not None else None,
        timeout_next=str(step["timeout_next"]) if step.get("timeout_next") is not None else None,
        cases=cases,
    )
