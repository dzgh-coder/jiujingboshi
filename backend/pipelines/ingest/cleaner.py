"""Text cleaner — normalises, strips HTML, removes boilerplate."""

from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser


# ---------------------------------------------------------------------------
# HTML stripper
# ---------------------------------------------------------------------------

class _MLStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.reset()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


def strip_html(raw: str) -> str:
    """Remove HTML tags, returning plain text."""
    stripper = _MLStripper()
    stripper.feed(raw)
    return stripper.text


# ---------------------------------------------------------------------------
# Normalisation patterns
# ---------------------------------------------------------------------------

# Common boilerplate lines (header/footer patterns)
BOILERPLATE_PATTERNS = [
    re.compile(r"^\d+$"),                          # standalone page numbers
    re.compile(r"^\d+\s*/\s*\d+$"),                # "1 / 10"
    re.compile(r"^第\s*\d+\s*页$"),                 # "第 1 页"
    re.compile(r"^Page\s+\d+$", re.IGNORECASE),
    re.compile(r"^[─═━]{5,}$"),                    # horizontal rules
    re.compile(r"^未经授权.*$"),                     # copyright boilerplate
    re.compile(r"^版权所有.*$"),
    re.compile(r"^翻印必究.*$"),
]


# ---------------------------------------------------------------------------
# TextCleaner
# ---------------------------------------------------------------------------

class TextCleaner:
    """Normalises document text: strip tags, normalise whitespace, remove boilerplate."""

    async def clean(self, text: str, strip_html_tags: bool = True) -> str:
        """Return cleaned, normalised text.

        Parameters
        ----------
        text:
            Raw input text (may contain HTML, irregular whitespace, etc.).
        strip_html_tags:
            When ``True`` (default), HTML tags are stripped.
        """
        if strip_html_tags:
            text = strip_html(text)

        # Normalise Unicode (NFKC: compatibility decomposition + composition)
        text = unicodedata.normalize("NFKC", text)

        # Collapse repeated whitespace (but preserve single newlines)
        text = re.sub(r"[^\S\n]+", " ", text)   # horizontal whitespace → single space
        text = re.sub(r"\n{3,}", "\n\n", text)  # max 2 consecutive newlines

        # Remove boilerplate lines
        lines = text.splitlines()
        cleaned_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                cleaned_lines.append("")
                continue
            if any(pat.match(stripped) for pat in BOILERPLATE_PATTERNS):
                continue
            cleaned_lines.append(stripped)

        text = "\n".join(cleaned_lines)

        # Strip leading/trailing whitespace
        text = text.strip()

        return text

    async def clean_documents(self, docs: "list[Document]") -> "list[Document]":  # noqa: F821
        """Clean every Document's ``page_content`` in-place and return the list."""
        from langchain_core.documents import Document  # kept local for test isolation

        for doc in docs:
            doc.page_content = await self.clean(doc.page_content)
        return docs
