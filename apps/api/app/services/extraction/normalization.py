from __future__ import annotations

import re
import unicodedata


class TextNormalizationService:
    def normalize(self, text: str) -> str:
        normalized = unicodedata.normalize("NFC", text)
        normalized = normalized.replace("\x00", "")
        normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
        normalized = "".join(
            char
            for char in normalized
            if char == "\n" or char == "\t" or unicodedata.category(char)[0] != "C"
        )
        normalized = re.sub(r"[ \f\v]+", " ", normalized)
        normalized = re.sub(r" *\n *", "\n", normalized)
        normalized = re.sub(r"\n{3,}", "\n\n", normalized)
        return normalized.strip()

    def word_count(self, text: str) -> int:
        return len(re.findall(r"\b\S+\b", text))
