# SPDX-License-Identifier: Apache-2.0

import json
import sys

import pytest

from mlx.warnings import warnings_wrapper


@pytest.mark.parametrize(
    ("text", "minimum_score", "expected_status"),
    [
        ("Your code has been rated at 9.75/10", "9", 0),
        ("Your code has been rated at 9.00/10 (previous run: 8.00/10, +1.00)", "9", 0),
        ("Your code has been rated at 8.99/10", "9", 1),
        ("Your code has been rated at -0.25/10", "0", 1),
        ("Your code has been rated at 9.00/100", "9", 1),
        ("There is no rating in this log", "9", 1),
        ("Your code has been rated at 8.00/10\nYour code has been rated at 7.00/10", "9", 2),
    ],
)
def test_pylint_score_limits(tmp_path, text, minimum_score, expected_status):
    log = tmp_path / "pylint.log"
    log.write_text(text + "\n", encoding="utf-8")
    assert warnings_wrapper(["--pylint", minimum_score, str(log)]) == expected_status


def test_pylint_score_config(tmp_path, caplog):
    config = tmp_path / "warnings.json"
    config.write_text(json.dumps({
        "pylint": {"enabled": True, "min": 0, "max": 0, "min_score": 8.25},
    }), encoding="utf-8")
    log = tmp_path / "pylint.log"
    log.write_text("Your code has been rated at 8.24/10\n", encoding="utf-8")

    assert warnings_wrapper(["--config", str(config), str(log)]) == 1
    assert "score 8.24/10 is below the minimum 8.25/10" in caplog.text


def test_pylint_score_command_with_stderr():
    script = (
        "import sys\n"
        "print('Your code has been rated at 9.50/10')\n"
        "print('A diagnostic on stderr', file=sys.stderr)\n"
        "sys.exit(1)\n"
    )
    assert warnings_wrapper([
        "--pylint", "9", "--ignore-retval", "--command", sys.executable, "-c", script,
    ]) == 0


def test_zero_pylint_score_threshold_conflicts_with_config(tmp_path):
    config = tmp_path / "warnings.json"
    config.write_text("{}", encoding="utf-8")
    log = tmp_path / "pylint.log"
    log.write_text("Your code has been rated at 9.50/10\n", encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        warnings_wrapper(["--config", str(config), "--pylint", "0", str(log)])
    assert exc_info.value.code == 2


def test_rejects_nonfinite_pylint_threshold(tmp_path, capsys):
    log = tmp_path / "pylint.log"
    log.write_text("Your code has been rated at 9.50/10\n", encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        warnings_wrapper(["--pylint", "nan", str(log)])
    assert exc_info.value.code == 2
    assert "finite score" in capsys.readouterr().err
