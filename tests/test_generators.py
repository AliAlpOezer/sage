import pytest

from sage.adapters.chat_generator import OpenRouterGenerator
from sage.config import Settings
from sage.evals.generators import parse_verdict
from sage.evals.harness import variant_settings

KEYS = (("OPENROUTER_API_KEY_1", "k"),)


def test_the_models_after_the_comma_are_backups():
    generator = OpenRouterGenerator(
        Settings(openrouter_api_keys=KEYS, generation_model="a/free:free, b/paid")
    )
    assert generator.model == "a/free:free"
    assert generator.options["models"] == ["a/free:free", "b/paid"]


def test_a_single_model_sends_no_backups():
    generator = OpenRouterGenerator(Settings(openrouter_api_keys=KEYS, generation_model="a/only"))
    assert "models" not in generator.options


def test_an_eval_run_keeps_to_one_model(monkeypatch):
    monkeypatch.setenv("SAGE_GENERATION_MODEL", "a/free:free,b/paid")
    assert variant_settings("baseline").generation_model == "a/free:free"


def test_a_verdict_counts_each_known_fact_once():
    verdict = parse_verdict('{"stated": [1, 1, 3, 9, "2"], "declined": false, "unsupported": ["x"]}', 3)
    assert verdict == {"stated": 2, "declined": False, "unsupported": ["x"]}


def test_a_verdict_without_its_lists_is_refused():
    with pytest.raises(ValueError, match="lists"):
        parse_verdict('{"declined": true}', 3)
