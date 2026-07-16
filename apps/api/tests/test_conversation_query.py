from __future__ import annotations

from app.services.conversation_query import (
    ChatHistoryMessage,
    ConversationQueryPreparer,
    select_bounded_history,
)
from app.services.conversations import deterministic_title


def test_standalone_question_is_unchanged() -> None:
    preparer = ConversationQueryPreparer(max_query_characters=200)

    query = preparer.prepare(
        current_question="What is the vacation policy for full-time employees?",
        history=[ChatHistoryMessage(role="user", content="Tell me about benefits.")],
    )

    assert query == "What is the vacation policy for full-time employees?"


def test_follow_up_question_uses_recent_user_topic() -> None:
    preparer = ConversationQueryPreparer(max_query_characters=200)

    query = preparer.prepare(
        current_question="What about contractors?",
        history=[
            ChatHistoryMessage(role="user", content="What is the vacation policy?"),
            ChatHistoryMessage(role="assistant", content="Employees receive 20 paid days."),
        ],
    )

    assert query == "Regarding What is the vacation policy?: What about contractors?"


def test_follow_up_query_is_bounded() -> None:
    preparer = ConversationQueryPreparer(max_query_characters=60)

    query = preparer.prepare(
        current_question="What about them?",
        history=[ChatHistoryMessage(role="user", content="x" * 200)],
    )

    assert len(query) == 60


def test_bounded_history_preserves_chronological_order_and_token_limit() -> None:
    selected = select_bounded_history(
        messages=[
            ChatHistoryMessage(role="user", content="first"),
            ChatHistoryMessage(role="assistant", content="second"),
            ChatHistoryMessage(role="user", content="third"),
        ],
        max_messages=2,
        max_tokens=100,
    )

    assert [message.content for message in selected] == ["second", "third"]


def test_deterministic_title_collapses_controls_and_truncates() -> None:
    title = deterministic_title("  What\nis\tvacation policy for contractors and employees?  ", 30)

    assert title == "What is vacation policy for..."
