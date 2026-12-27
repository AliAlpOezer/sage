from dataclasses import replace

from sage.adapters.chat_generator import corpus_scope, system_prompt
from sage.config import Settings


def test_scope_names_configured_sources_in_reader_form():
    settings = replace(Settings(), snapshot="", sources=("langchain", "qdrant", "neo4j-graphrag"))
    assert corpus_scope(settings) == "LangChain, Qdrant and Neo4j GraphRAG for Python"


def test_scope_of_a_snapshot_is_its_own_sources():
    settings = replace(Settings(), snapshot="langchain-2026-11-16", sources=("langchain", "qdrant"))
    assert corpus_scope(settings) == "LangChain"


def test_prompt_states_scope_and_off_topic_rules():
    prompt = system_prompt(replace(Settings(), snapshot="", sources=("langchain",)))
    assert "LangChain documentation" in prompt
    assert "Do not\n  describe, summarize or quote the excerpts" in prompt
    assert "suggest two or three example\n  questions" in prompt
