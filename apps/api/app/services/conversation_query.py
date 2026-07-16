from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.generation import estimate_tokens

FOLLOW_UP_MARKERS = {
    "it",
    "that",
    "they",
    "them",
    "those",
    "these",
    "there",
    "this",
}


@dataclass(frozen=True)
class ChatHistoryMessage:
    role: str
    content: str


class ConversationQueryPreparer:
    def __init__(self, *, max_query_characters: int) -> None:
        self.max_query_characters = max_query_characters

    def prepare(self, *, current_question: str, history: list[ChatHistoryMessage]) -> str:
        question = collapse_whitespace(current_question)
        if self._is_standalone(question):
            return question[: self.max_query_characters]

        previous_user = next(
            (message.content for message in reversed(history) if message.role == "user"),
            "",
        )
        if not previous_user:
            return question[: self.max_query_characters]
        topic = collapse_whitespace(previous_user)
        return f"Regarding {topic}: {question}"[: self.max_query_characters]

    def _is_standalone(self, question: str) -> bool:
        lower = question.lower()
        if lower.startswith("what about") or lower.startswith("how about"):
            return False
        words = set(re.findall(r"[a-zA-Z']+", lower))
        if len(words) <= 5 and words.intersection(FOLLOW_UP_MARKERS):
            return False
        if len(words) <= 4:
            return False
        return True


def select_bounded_history(
    *,
    messages: list[ChatHistoryMessage],
    max_messages: int,
    max_tokens: int,
) -> list[ChatHistoryMessage]:
    selected: list[ChatHistoryMessage] = []
    used_tokens = 0
    for message in reversed(messages):
        if len(selected) >= max_messages:
            break
        token_count = estimate_tokens(message.content)
        if used_tokens + token_count > max_tokens:
            continue
        selected.append(message)
        used_tokens += token_count
    return list(reversed(selected))


def collapse_whitespace(value: str) -> str:
    return " ".join(value.strip().split())
