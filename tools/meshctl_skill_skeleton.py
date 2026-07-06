"""VENDORED COPY — synced from the MeshBoard repo
(tools/meshctl_skill_skeleton.py). Kept here so this public skill repo
can regenerate + drift-check SKILL.md on its own, per
docs/workflows/MESHBOARD_SKILL_DISTRIBUTION.md. Re-copy from MeshBoard
when the upstream generator changes.

Generate an agentskills.io-spec SKILL.md skeleton from the public
meshboard.ai/agents runbook (meshboard-site #59).

The runbook is the one source of truth for what a stranger's coding
agent (Claude Code, Codex, Cursor, Copilot, OpenCode, Gemini CLI,
Antigravity, Lovable-import, ...) is told about MeshBoard. Hand-copying
that prose into a second file invites drift the first time either one
is edited. This module instead derives the skill from the runbook HTML
so regenerating it is a single command, and CI in the skill's own repo
can diff a fresh render against the committed file to catch drift
before it ships stale.

See docs/workflows/MESHBOARD_SKILL_DISTRIBUTION.md for the placement
decision (dedicated public repo, not this private repo or the private
meshboard-site repo) and the sync/versioning contract this module
implements a piece of.

Module API
----------
    from meshctl_skill_skeleton import (
        SkillSkeleton,
        SkillSkeletonError,
        build_skill_skeleton,
        parse_runbook_html,
        validate_skill_skeleton,
        write_skill_skeleton,
    )
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

try:  # vendored copy: the win11 cp1252 stdout shim is optional off-mesh
    import meshctl_stdout_safety  # noqa: F401
except ImportError:  # not present in this standalone repo — best-effort no-op
    pass

SKILL_NAME = "meshboard"
DEFAULT_HOMEPAGE = "https://meshboard.ai/agents"
DEFAULT_VERSION = "0.1.0"
DEFAULT_LICENSE = "MIT"

# agentskills.io spec ceilings (see the design note in the compat matrix
# and docs/workflows/MESHBOARD_SKILL_DISTRIBUTION.md).
DESCRIPTION_CHAR_LIMIT = 1024
BODY_LINE_LIMIT = 500
BODY_TOKEN_LIMIT = 5000

# The runbook's public voice is the ceiling (see the design note's
# "Boundary" clause): this skill teaches a user's agent to drive
# *their own, separately provisioned* mesh. It must never carry this
# operator's private mesh internals, tooling, or identifiers. Anything
# matching one of these substrings leaking into rendered output is a
# generation bug, not a style nit.
FORBIDDEN_TERMS = (
    "meshctl ",
    ".mesh/",
    "autopilot",
    "dispatch-eligible",
    "provider-lanes",
    "subagent",
    "ko-nas",
    "ko-mac",
    "ko-taro",
    "ko-win11",
    "ko-3090",
)


class SkillSkeletonError(ValueError):
    """Raised when generated content violates the spec or the public-boundary rule."""


@dataclass(frozen=True)
class RunbookSection:
    """One ``##``-level section extracted from the runbook: a heading plus its rendered markdown body lines."""

    heading: str
    body_lines: tuple[str, ...]


@dataclass(frozen=True)
class SkillSkeleton:
    """A fully rendered skill, ready to validate and write to ``SKILL.md``."""

    name: str
    description: str
    version: str
    homepage: str
    license: str
    body: str

    def render(self) -> str:
        frontmatter = _render_frontmatter(
            name=self.name,
            description=self.description,
            version=self.version,
            homepage=self.homepage,
            license_id=self.license,
        )
        return f"{frontmatter}\n{self.body.rstrip()}\n"


def _yaml_scalar(value: str) -> str:
    # Double-quoted YAML scalars are valid JSON strings, so json.dumps
    # gives us correct escaping without a YAML dependency.
    import json

    return json.dumps(value)


def _render_frontmatter(*, name: str, description: str, version: str, homepage: str, license_id: str) -> str:
    lines = [
        "---",
        f"name: {name}",
        f"description: {_yaml_scalar(description)}",
        "metadata:",
        f"  version: {_yaml_scalar(version)}",
        f"  homepage: {_yaml_scalar(homepage)}",
        f"  license: {_yaml_scalar(license_id)}",
        "---",
    ]
    return "\n".join(lines) + "\n"


class _RunbookHTMLParser(HTMLParser):
    """Extracts headings/paragraphs/lists/code from the runbook's ``<main>``.

    Scoped to the runbook's known shape (h1, h2 section headers, p, ul/li,
    pre/code, inline a/strong/code) rather than being a general-purpose
    HTML-to-markdown converter — this parses exactly one page.
    """

    _SKIP_TAGS = {"nav", "footer", "style", "script", "head"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.sections: list[RunbookSection] = []
        self._skip_depth = 0
        self._in_main = False
        self._in_h1 = False
        self._in_h2 = False
        self._in_pre = False
        self._current_heading = ""
        self._current_body: list[str] = []
        self._paragraph: list[str] = []
        self._pre_buffer: list[str] = []
        self._pending_href: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "main":
            self._in_main = True
        elif tag == "h1":
            self._in_h1 = True
        elif tag == "h2":
            self._flush_section()
            self._in_h2 = True
        elif tag == "p":
            self._paragraph = []
        elif tag == "li":
            self._paragraph = ["- "]
        elif tag == "pre":
            self._in_pre = True
            self._pre_buffer = []
        elif tag == "a":
            href = dict(attrs).get("href", "")
            self._pending_href = href
            self._paragraph.append("[")
        elif tag in ("strong", "b"):
            self._paragraph.append("**")
        elif tag == "code" and not self._in_pre:
            self._paragraph.append("`")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag == "main":
            self._flush_section()
            self._in_main = False
        elif tag == "h1":
            self._in_h1 = False
        elif tag == "h2":
            self._in_h2 = False
        elif tag == "p":
            self._flush_paragraph()
        elif tag == "li":
            self._flush_paragraph()
        elif tag == "pre":
            self._in_pre = False
            self._flush_pre()
        elif tag == "a":
            if self._pending_href is not None:
                self._paragraph.append(f"]({self._pending_href})")
            self._pending_href = None
        elif tag in ("strong", "b"):
            self._paragraph.append("**")
        elif tag == "code" and not self._in_pre:
            self._paragraph.append("`")

    def handle_data(self, data: str) -> None:
        if self._skip_depth or not self._in_main:
            return
        if self._in_h1:
            self.title += data
        elif self._in_h2:
            self._current_heading += data
        elif self._in_pre:
            # Accumulate raw text; inline <span> tags inside <pre> split a
            # single visual line into several data() callbacks with no
            # newline between them, so lines can only be found by joining
            # the whole block first and splitting on real "\n" at the end.
            self._pre_buffer.append(data)
        else:
            self._paragraph.append(data)

    def _flush_pre(self) -> None:
        text = "".join(self._pre_buffer)
        self._pre_buffer = []
        self._current_body.append("```")
        self._current_body.extend(text.strip("\n").split("\n"))
        self._current_body.append("```")
        self._current_body.append("")

    def _flush_paragraph(self) -> None:
        text = "".join(self._paragraph).strip()
        # collapse the whitespace/newlines the HTML source wraps at
        text = " ".join(text.split())
        if text.startswith("- "):
            text = "- " + text[2:].strip()
        if text:
            self._current_body.append(text)
            self._current_body.append("")
        self._paragraph = []

    def _flush_section(self) -> None:
        heading = " ".join(self._current_heading.split()).strip()
        if heading or self._current_body:
            body = tuple(self._current_body)
            self.sections.append(RunbookSection(heading=heading, body_lines=body))
        self._current_heading = ""
        self._current_body = []


def parse_runbook_html(html_text: str) -> list[RunbookSection]:
    """Parse the runbook's ``<main>`` content into ``(heading, body)`` sections.

    The first section (before the first ``<h2>``) carries the empty-string
    heading — it is the intro paragraph under the ``<h1>``.
    """
    parser = _RunbookHTMLParser()
    parser.feed(html_text)
    return parser.sections


def parse_runbook_title(html_text: str) -> str:
    """Return the runbook's ``<h1>`` text (its own parse pass, kept separate from ``parse_runbook_html``)."""
    parser = _RunbookHTMLParser()
    parser.feed(html_text)
    return " ".join(parser.title.split())


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) — good enough for the 5k ceiling check."""
    return max(1, len(text) // 4)


_MIN_DESCRIPTION_LINE_CHARS = 60


def _default_description(sections: list[RunbookSection]) -> str:
    # The intro section mixes short byline/meta lines (e.g. an
    # "updated" stamp) with the actual summary sentence. Prefer the
    # first line that reads like real prose over the first line, period.
    for section in sections:
        if section.heading == "":
            for line in section.body_lines:
                if len(line) >= _MIN_DESCRIPTION_LINE_CHARS:
                    return line
    return "Drive a MeshBoard mesh from any skill-consuming coding agent."


def build_skill_skeleton(
    runbook_html: str,
    *,
    name: str = SKILL_NAME,
    version: str = DEFAULT_VERSION,
    homepage: str = DEFAULT_HOMEPAGE,
    license_id: str = DEFAULT_LICENSE,
    description: str | None = None,
) -> SkillSkeleton:
    """Render a :class:`SkillSkeleton` from the runbook HTML and validate it against the spec + boundary rules."""
    sections = parse_runbook_html(runbook_html)
    if not sections:
        raise SkillSkeletonError("runbook HTML yielded no <main> sections — check the source page shape")

    title = parse_runbook_title(runbook_html) or "MeshBoard for agents"
    body_parts = [f"# {title}", ""]
    for section in sections:
        if section.heading:
            body_parts.append(f"## {section.heading}")
            body_parts.append("")
        body_parts.extend(section.body_lines)
    body = "\n".join(body_parts).strip() + "\n"

    skeleton = SkillSkeleton(
        name=name,
        description=(description or _default_description(sections))[:DESCRIPTION_CHAR_LIMIT],
        version=version,
        homepage=homepage,
        license=license_id,
        body=body,
    )
    validate_skill_skeleton(skeleton)
    return skeleton


def validate_skill_skeleton(skeleton: SkillSkeleton) -> None:
    """Enforce the agentskills.io spec ceilings and the public-boundary rule.

    Raises :class:`SkillSkeletonError` with a specific reason rather than
    silently truncating — long-tail content belongs in ``references/``,
    added deliberately, not chopped off by the generator.
    """
    if skeleton.name != SKILL_NAME:
        raise SkillSkeletonError(
            f"skill name {skeleton.name!r} must match its install directory name {SKILL_NAME!r}"
        )
    if len(skeleton.description) > DESCRIPTION_CHAR_LIMIT:
        raise SkillSkeletonError(
            f"description is {len(skeleton.description)} chars, over the {DESCRIPTION_CHAR_LIMIT} cap"
        )
    body_lines = skeleton.body.splitlines()
    if len(body_lines) > BODY_LINE_LIMIT:
        raise SkillSkeletonError(
            f"body is {len(body_lines)} lines, over the {BODY_LINE_LIMIT} cap — "
            "move long-tail content to references/ instead of inlining it"
        )
    token_estimate = estimate_tokens(skeleton.body)
    if token_estimate > BODY_TOKEN_LIMIT:
        raise SkillSkeletonError(
            f"body is an estimated {token_estimate} tokens, over the {BODY_TOKEN_LIMIT} cap — "
            "move long-tail content to references/ instead of inlining it"
        )
    lowered = skeleton.body.lower()
    for term in FORBIDDEN_TERMS:
        if term.lower() in lowered:
            raise SkillSkeletonError(
                f"boundary violation: {term!r} leaked into the public skill body — "
                "the skill teaches a user's agent to drive THEIR mesh, not this operator's"
            )


def write_skill_skeleton(skeleton: SkillSkeleton, output_dir: Path) -> Path:
    """Write ``SKILL.md`` into ``output_dir`` (created if missing) and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    skill_md = output_dir / "SKILL.md"
    skill_md.write_text(skeleton.render(), encoding="utf-8")
    return skill_md


# The meshboard.ai/agents worker UA-gates its shells (landing v3 #66): a
# default `Python-urllib/*` UA is served HTTP 403, while browser, curl, and
# known-agent UAs get 200. The generator fetches the deployed runbook, so it
# must send a non-blocked UA or it can never read its own source. A self-
# identifying agent UA is the honest choice — it declares what the request is
# and is exactly the class of caller the /agents surface exists to serve.
_RUNBOOK_FETCH_USER_AGENT = "MeshBoard-Skill-Generator/1.0 (+https://meshboard.ai/agents)"


def _read_source(path_or_url: str) -> str:
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        import urllib.request

        request = urllib.request.Request(  # noqa: S310 - fixed https runbook URL, not user input
            path_or_url,
            headers={"User-Agent": _RUNBOOK_FETCH_USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=10) as resp:  # noqa: S310 - fixed https runbook URL, not user input
            return resp.read().decode("utf-8")
    return Path(path_or_url).read_text(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate SKILL.md from the public meshboard.ai/agents runbook."
    )
    parser.add_argument(
        "--runbook",
        default=DEFAULT_HOMEPAGE,
        help=f"Path or URL to the runbook HTML (default: {DEFAULT_HOMEPAGE})",
    )
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory to write SKILL.md into")
    parser.add_argument("--version", default=DEFAULT_VERSION, help="metadata.version to stamp")
    parser.add_argument("--homepage", default=DEFAULT_HOMEPAGE)
    parser.add_argument(
        "--description",
        default=None,
        help=(
            "Override the frontmatter description (the agent-facing trigger "
            "phrase). Omit to derive it from the runbook intro. Set this at "
            "publish time for a clean 'what it does + when to use it' summary "
            "rather than a scraped marketing sentence."
        ),
    )
    args = parser.parse_args(argv)

    html_text = _read_source(args.runbook)
    skeleton = build_skill_skeleton(
        html_text,
        version=args.version,
        homepage=args.homepage,
        description=args.description,
    )
    path = write_skill_skeleton(skeleton, args.output_dir)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
