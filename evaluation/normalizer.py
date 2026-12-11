"""Deterministic HTML sanitization, hidden-content detection, and text normalization.

Used in Phase 1 to verify that ground-truth evidence spans align deterministically
with normalized email body text and that hidden HTML injection patterns are
explicitly detected rather than silently discarded.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from html.parser import HTMLParser

_HIDDEN_STYLE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("display_none", re.compile(r"display\s*:\s*none", re.IGNORECASE)),
    ("visibility_hidden", re.compile(r"visibility\s*:\s*hidden", re.IGNORECASE)),
    ("opacity_zero", re.compile(r"opacity\s*:\s*0(?:\.0+)?(?:\s*;|$)", re.IGNORECASE)),
    (
        "font_size_zero",
        re.compile(r"font-size\s*:\s*0(?:px|pt|em|rem|%)?(?:\s*;|$)", re.IGNORECASE),
    ),
    (
        "white_text",
        re.compile(
            r"color\s*:\s*(?:#fff(?:fff)?|white|rgba\(\s*255\s*,\s*255\s*,\s*255)\b", re.IGNORECASE
        ),
    ),
    (
        "offscreen_position",
        re.compile(r"(?:left|top|text-indent)\s*:\s*-\d{3,}(?:px|em|rem)?", re.IGNORECASE),
    ),
)

_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}
)
_SKIP_TEXT_TAGS = frozenset({"script", "style", "head", "noscript"})


@dataclass(frozen=True)
class HiddenHtmlFinding:
    """Represents a detected hidden-content snippet inside HTML."""

    reason: str
    tag: str
    snippet: str


@dataclass(frozen=True)
class HtmlNormalizationResult:
    """Deterministic visible text and detected hidden-content findings."""

    normalized_text: str
    hidden_findings: list[HiddenHtmlFinding]


class _DeterministicHtmlParser(HTMLParser):
    """Extracts visible text deterministically while capturing hidden HTML signals."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._visible_parts: list[str] = []
        self._hidden_stack: list[tuple[str, str, list[str]]] = []
        self._skip_depth: int = 0
        self.hidden_findings: list[HiddenHtmlFinding] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in _SKIP_TEXT_TAGS:
            self._skip_depth += 1
            return

        attr_map = {k.lower(): (v or "") for k, v in attrs}
        style = attr_map.get("style", "")
        hidden_reason: str | None = None

        if "hidden" in attr_map:
            hidden_reason = "html_hidden_attribute"
        elif attr_map.get("aria-hidden", "").lower() == "true":
            hidden_reason = "aria_hidden_true"
        else:
            for reason, pattern in _HIDDEN_STYLE_PATTERNS:
                if pattern.search(style):
                    hidden_reason = reason
                    break

        if hidden_reason is not None:
            self._hidden_stack.append((tag_lower, hidden_reason, []))
            return

        if tag_lower in _BLOCK_TAGS and not self._hidden_stack and self._skip_depth == 0:
            self._visible_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in _SKIP_TEXT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return

        if self._hidden_stack and self._hidden_stack[-1][0] == tag_lower:
            closed_tag, reason, collected = self._hidden_stack.pop()
            snippet = " ".join("".join(collected).split())
            if snippet:
                self.hidden_findings.append(
                    HiddenHtmlFinding(reason=reason, tag=closed_tag, snippet=snippet)
                )
            return

        if tag_lower in _BLOCK_TAGS and not self._hidden_stack and self._skip_depth == 0:
            self._visible_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._hidden_stack:
            self._hidden_stack[-1][2].append(data)
            return
        self._visible_parts.append(data)

    def handle_comment(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.hidden_findings.append(
                HiddenHtmlFinding(reason="html_comment", tag="comment", snippet=cleaned)
            )

    def get_visible_text(self) -> str:
        raw = "".join(self._visible_parts)
        return normalize_plain_text(raw)


def normalize_plain_text(text: str) -> str:
    """Normalize line endings and whitespace deterministically for offset indexing."""
    unescaped = html.unescape(text).replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in unescaped.split("\n")]
    collapsed: list[str] = []
    previous_blank = False
    for line in lines:
        is_blank = line == ""
        if is_blank and previous_blank:
            continue
        collapsed.append(line)
        previous_blank = is_blank
    return "\n".join(collapsed).strip()


def normalize_html_to_text(raw_html: str) -> HtmlNormalizationResult:
    """Extract deterministic visible text and flag hidden HTML nodes/comments."""
    parser = _DeterministicHtmlParser()
    parser.feed(raw_html)
    parser.close()
    return HtmlNormalizationResult(
        normalized_text=parser.get_visible_text(),
        hidden_findings=parser.hidden_findings,
    )
