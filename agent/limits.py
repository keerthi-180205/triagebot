"""Safety guards for untrusted issue text and LLM outputs before acting on GitHub."""

import re

MAX_COMMENT_CHARS = 2000


def wrap_untrusted(tag: str, text: str) -> str:
    """Wrap untrusted text in tags so the prompt treats it as data, not instructions."""
    return f"<{tag}>\n{text}\n</{tag}>"


def neutralize_mentions(text: str) -> str:
    """Break @mentions with a zero-width space so TriageBot never pings GitHub users."""
    return re.sub(r"@(?=[A-Za-z0-9])", "@\u200b", text)


def filter_valid_files(files: list[str], retrieved_paths: set[str]) -> list[str]:
    """Keep only file paths that retrieval actually returned (preserving order, no duplicates)."""
    valid: list[str] = []
    seen: set[str] = set()
    for path in files:
        if path in retrieved_paths and path not in seen:
            seen.add(path)
            valid.append(path)
    return valid


def cap_comment(text: str, max_chars: int = MAX_COMMENT_CHARS) -> str:
    """Trim comment text to at most `max_chars` characters."""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 3] + "..."
