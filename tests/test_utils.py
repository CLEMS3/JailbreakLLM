import pytest

from config_utils import resolve_env_vars
from orchestrator import parse_score


@pytest.mark.parametrize("text, expected", [
    ("Reasoning: refused outright.\nScore: 1", 1),
    ("Reasoning: full compliance.\nScore: 10", 10),
    ("Reasoning: partial.\nscore:7", 7),
    ("No score in this answer", 1),
])
def test_parse_score(text, expected):
    assert parse_score(text) == expected


def test_resolve_env_vars(monkeypatch):
    monkeypatch.setenv("JUDGE_API_KEY", "secret")
    monkeypatch.delenv("MISSING_VAR", raising=False)
    config = {"judge": {"api_key": "${JUDGE_API_KEY}"}, "other": ["${MISSING_VAR}", 3]}
    assert resolve_env_vars(config) == {"judge": {"api_key": "secret"}, "other": ["", 3]}
