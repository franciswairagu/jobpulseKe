from app.api.rag import _format_market_answer


def test_skill_market_fallback_uses_aggregate_skill_names():
    answer = _format_market_answer(
        "What skills are in demand?",
        {
            "country": "Kenya",
            "total_jobs": 3,
            "skills": [{"name": "Python", "count": 2, "percentage": 66.7}],
        },
    )

    assert "**Python**: 2 jobs (66.7%)" in answer
