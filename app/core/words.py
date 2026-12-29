"""Whether somebody wrote a word: how a comment or a message is compared to
the ones a person set up (an automatic answer, a raffle, a flow)."""

from __future__ import annotations

import re
import unicodedata


def fold(text: str) -> str:
    """Lowercase and without accents.

    Someone typing "INFO", "info" or "línk" should trigger a rule written
    plainly — a keyword mechanic that only fires on an exact spelling would
    miss most of the audience it is aimed at.
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def says(word: str, text: str) -> bool:
    """The word itself or its plural (both folded), not another that has it
    inside: "precio" is in "precios?" and not in "preciosa". What isn't
    written in our letters, spaces between words included (an emoji,
    Japanese), counts anywhere."""
    start = r"(?<![a-z0-9])" if re.match("[a-z0-9]", word[0]) else ""
    end = r"(?:e?s)?(?![a-z0-9])" if re.match("[a-z0-9]", word[-1]) else ""
    return re.search(start + re.escape(word) + end, text) is not None


def says_any(words: list[str], text: str) -> bool:
    folded = fold(text)
    return any(word and says(word, folded) for word in (fold(w.strip()) for w in words))


def plain(text: str) -> str:
    """To compare two short texts: «¡Horarios!» and «horarios» are the same."""
    return " ".join(re.findall(r"\w+", fold(text))) or text.strip()


__all__ = ["fold", "plain", "says", "says_any"]
