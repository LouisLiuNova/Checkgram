from __future__ import annotations

from pathlib import Path

import pytest

from checkgram.config_codec import (
    dump_config_toml,
    parse_toml_text,
    validate_workflow_draft,
)
from checkgram.db.models import AppSettings, WorkflowRecord
from checkgram.errors import ConfigError


def test_round_trip_toml_matches_example() -> None:
    example_text = (Path(__file__).parents[1] / "config.toml").read_text(encoding="utf-8")
    parsed = parse_toml_text(example_text)

    settings = AppSettings(
        id=1,
        timezone=parsed.app.timezone,
        step_timeout=parsed.app.step_timeout,
    )
    records = [
        WorkflowRecord(
            id=wf.id,
            name=wf.id,
            account_id=wf.account_id,
            target=wf.target,
            enabled=True,
            times_json='["08:00"]',
            steps_json=(
                '[{"id":"start","type":"send","text":"/start","next":"result"},'
                '{"id":"result","type":"wait","cases":['
                '{"id":"success","match":"contains","value":"签到成功","next":"success"},'
                '{"id":"already-done","match":"contains","value":"今日已签到","next":"success"},'
                '{"id":"rejected","match":"contains","value":"失败","next":"failure"}]}]'
            ),
        )
        for wf in parsed.workflows
    ]
    dumped = dump_config_toml(settings, records)
    reparsed = parse_toml_text(dumped)
    assert reparsed == parsed


def test_validate_workflow_draft_strips_prefix_on_error() -> None:
    settings = AppSettings(id=1, timezone="Asia/Shanghai", step_timeout=30)
    with pytest.raises(ConfigError) as exc_info:
        validate_workflow_draft(
            settings,
            {
                "id": "bad",
                "account": "primary",
                "target": "@bot",
                "times": ["8:00"],
                "steps": [{"id": "s1", "type": "send", "text": "/hi", "next": "success"}],
            },
        )
    assert exc_info.value.path == "times[0]"


def test_dump_config_toml_handles_empty_workflows() -> None:
    settings = AppSettings(id=1, timezone="UTC", step_timeout=20)
    dumped = dump_config_toml(settings, [])
    parsed = parse_toml_text(dumped)
    assert parsed.app.timezone == "UTC"
    assert parsed.workflows == ()
