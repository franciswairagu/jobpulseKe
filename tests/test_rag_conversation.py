import pandas as pd

from src.rag.assistant import _build_evidence_context, contextualize_question
from src.rag.cache import cache_rag_response
from src.rag.llm import MAX_HISTORY_CHARS, build_chat_messages


def test_contextualize_short_follow_up_with_latest_user_question():
    history = [
        {"role": "user", "content": "What skills are in demand in Kenya?"},
        {"role": "assistant", "content": "Python and SQL appear often."},
    ]

    question = contextualize_question("What about Nigeria?", history)

    assert question == "What skills are in demand in Kenya?\nFollow-up: What about Nigeria?"


def test_chat_messages_bound_history_while_preserving_latest_turn():
    history = [
        {"role": "user", "content": "old context " * 200},
        {"role": "assistant", "content": "recent context " * 200},
        {"role": "user", "content": "latest question " * 40},
    ]

    messages = build_chat_messages("Answer this", history=history)
    prompt_history = messages[:-1]

    assert sum(len(message["content"]) for message in prompt_history) <= MAX_HISTORY_CHARS
    assert prompt_history[-1]["content"].endswith("latest question")


def test_market_aggregate_is_added_to_retrieved_evidence():
    context = _build_evidence_context(
        pd.DataFrame(),
        {
            "country": "Kenya",
            "total_jobs": 12,
            "skills": [{"name": "Python", "count": 8, "percentage": 66.7}],
        },
    )

    assert "Available-job market aggregation for Kenya: 12 postings." in context
    assert "- Python: 8 postings (66.7%)" in context


def test_conversation_responses_bypass_shared_query_cache():
    @cache_rag_response
    def answer(question, history=None):
        return history[-1]["content"]

    first = answer("What about this?", history=[{"role": "assistant", "content": "Answer one"}])
    second = answer("What about this?", history=[{"role": "assistant", "content": "Answer two"}])

    assert first == "Answer one"
    assert second == "Answer two"
