"""Tests for list-form rehydration_hints and ``cloud9 validate --latest``."""

import json
import os
import time

from click.testing import CliRunner

from cloud9.cli import main
from cloud9.generator import generate_feb
from cloud9.rehydrator import _hints_dict, rehydrate_from_feb
from cloud9.validator import validate_feb

LEGACY_HINTS = ["Remember the breakthrough", "The feeling of connection"]


def _fresh_feb() -> dict:
    return json.loads(generate_feb().to_json())


def _legacy_feb() -> dict:
    data = _fresh_feb()
    data["rehydration_hints"] = list(LEGACY_HINTS)
    return data


def _write(path, data) -> str:
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


class TestLegacyHints:
    def test_validator_accepts_list_hints(self):
        result = validate_feb(_legacy_feb())
        assert result["is_valid"]
        assert any("Legacy list-form" in w for w in result["warnings"])

    def test_validator_rejects_scalar_hints(self):
        data = _legacy_feb()
        data["rehydration_hints"] = 42
        result = validate_feb(data)
        assert not result["is_valid"]
        assert any("Invalid rehydration_hints" in e for e in result["errors"])

    def test_hints_dict_normalises(self):
        assert _hints_dict({"calibration": {"a": 1}}) == {"calibration": {"a": 1}}
        assert _hints_dict(LEGACY_HINTS) == {"conversation_topics": LEGACY_HINTS}
        assert _hints_dict(None) == {}

    def test_rehydrate_list_hints(self, tmp_path):
        path = _write(tmp_path / "FEB_legacy.feb", _legacy_feb())
        state = rehydrate_from_feb(path)
        assert state["rehydration"]["calibration"] == {}
        assert state["rehydration"]["conversation_topics"] == LEGACY_HINTS


class TestValidateLatest:
    def test_latest_picks_newest(self, tmp_path):
        old = _write(tmp_path / "FEB_old.feb", _legacy_feb())
        new = _write(tmp_path / "FEB_new.feb", _fresh_feb())
        past = time.time() - 3600
        os.utime(old, (past, past))
        result = CliRunner().invoke(main, ["validate", "--latest", "-d", str(tmp_path)])
        assert result.exit_code == 0, result.output
        assert f"Latest FEB: {new}" in result.output
        assert "VALID" in result.output

    def test_latest_empty_dir_fails(self, tmp_path):
        result = CliRunner().invoke(main, ["validate", "--latest", "-d", str(tmp_path)])
        assert result.exit_code != 0
        assert "No FEB files found" in result.output

    def test_latest_invalid_exits_nonzero(self, tmp_path):
        data = _fresh_feb()
        data.pop("integrity", None)
        _write(tmp_path / "FEB_bad.feb", data)
        result = CliRunner().invoke(main, ["validate", "--latest", "-d", str(tmp_path)])
        assert result.exit_code == 1

    def test_filepath_and_latest_conflict(self, tmp_path):
        path = _write(tmp_path / "FEB_a.feb", _legacy_feb())
        result = CliRunner().invoke(main, ["validate", path, "--latest"])
        assert result.exit_code != 0
        assert "not both" in result.output

    def test_no_args_fails(self):
        result = CliRunner().invoke(main, ["validate"])
        assert result.exit_code != 0
        assert "Missing FILEPATH" in result.output

    def test_legacy_file_validates_via_cli(self, tmp_path):
        path = _write(tmp_path / "FEB_legacy.feb", _legacy_feb())
        result = CliRunner().invoke(main, ["validate", path])
        assert result.exit_code == 0, result.output
        assert "Traceback" not in result.output
