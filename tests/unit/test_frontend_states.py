"""Static checks for the frontend states and repository copy rules (FE-02, FE-03, FE-04).

These tests parse the frontend source. They do not start a browser or a build.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"

EXCLUDED_DIRS = {"node_modules", ".next", "out", ".vercel"}
EXCLUDED_FILES = {"package-lock.json", "next-env.d.ts"}
SOURCE_SUFFIXES = {".ts", ".tsx", ".css", ".mjs", ".json", ".md", ".svg", ".example", ".txt"}


def source_files() -> list[Path]:
    files: list[Path] = []
    for path in FRONTEND.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.name in EXCLUDED_FILES:
            continue
        if path.suffix in SOURCE_SUFFIXES or path.name.startswith(".env"):
            files.append(path)
    return files


def read(relative: str) -> str:
    return (FRONTEND / relative).read_text(encoding="utf-8")


def test_abstention_state_is_rendered_feq04():
    form = read("components/QueryForm.tsx")
    card = read("components/AnswerCard.tsx")
    assert "abstained" in form
    assert "'abstained'" in form
    assert "AnswerCard" in form
    assert "abstention-card" in card
    assert "Reason code:" in card
    assert "No answer was produced" in card


def test_error_state_is_rendered_with_alert_role_feq04():
    form = read("components/QueryForm.tsx")
    assert 'role="alert"' in form
    assert "error-card" in form
    assert "HTTP status" in form
    assert "Request ID" in form


def test_citation_list_renders_page_and_section_feq04():
    citations = read("components/CitationList.tsx")
    assert "Page {citation.page}" in citations
    assert "section ${citation.section}" in citations
    assert "citation.doc_id" in citations
    assert "<ol" in citations
    form = read("components/QueryForm.tsx")
    assert "CitationList" in form
    assert "result.citations" in form


def test_stage_timings_are_rendered_feq04():
    form = read("components/QueryForm.tsx")
    for stage in ("embed_ms", "retrieval_ms", "guardrail_ms", "prompt_ms", "llm_ms", "total_ms"):
        assert stage in form, stage
    assert "Stage timings" in form


def test_frontend_has_no_emoji_or_em_dash_feq03():
    emoji_ranges = (
        (0x1F300, 0x1FAFF),
        (0x1F000, 0x1F2FF),
        (0x2600, 0x27BF),
        (0xFE00, 0xFE0F),
    )
    for path in source_files():
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"em dash in {path}"
        assert "\u2013" not in text, f"en dash in {path}"
        for character in text:
            code = ord(character)
            assert not any(low <= code <= high for low, high in emoji_ranges), (
                f"emoji code point U+{code:04X} in {path}"
            )


def test_frontend_sources_are_ascii():
    for path in source_files():
        text = path.read_text(encoding="utf-8")
        assert text.isascii(), f"non-ASCII character in {path}"


def test_icons_are_inline_svg_and_no_icon_fonts_feq03():
    icons = sorted((FRONTEND / "public" / "icons").glob("*.svg"))
    assert {path.name for path in icons} == {"alert.svg", "send.svg", "spinner.svg"}
    form = read("components/QueryForm.tsx")
    assert "<svg" in form
    assert "aria-hidden" in form
    for relative in (
        "components/QueryForm.tsx",
        "components/AnswerCard.tsx",
        "components/CitationList.tsx",
        "app/globals.css",
        "app/layout.tsx",
        "app/page.tsx",
    ):
        text = read(relative).lower()
        assert "font-awesome" not in text, relative
        assert "material-icons" not in text, relative
        assert "cdn" not in text, relative


def test_package_json_has_build_script_and_pinned_versions():
    package = json.loads(read("package.json"))
    assert "build" in package["scripts"]
    assert package["scripts"]["build"] == "next build"
    for section in ("dependencies", "devDependencies"):
        for name, version in package[section].items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"{name} is not pinned: {version}"


def test_public_configuration_only_feq02():
    gateway = read("lib/gateway.ts")
    assert "NEXT_PUBLIC_GATEWAY_URL" in gateway
    assert "NEXT_PUBLIC_GATEWAY_KEY" in gateway
    assert "X-API-Key" in gateway
    for relative in (
        "lib/gateway.ts",
        "lib/types.ts",
        "components/QueryForm.tsx",
        "components/AnswerCard.tsx",
        "components/CitationList.tsx",
    ):
        text = read(relative)
        for match in re.finditer(r"process\.env\.([A-Za-z0-9_]+)", text):
            assert match.group(1).startswith("NEXT_PUBLIC_"), f"{relative}: {match.group(1)}"
    env_example = read(".env.example")
    for line in env_example.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            assert line.split("=", 1)[0].startswith("NEXT_PUBLIC_"), line


def test_reduced_motion_and_focus_are_styled_feq03():
    css = read("app/globals.css")
    assert "prefers-reduced-motion: reduce" in css
    assert ":focus-visible" in css
    assert "outline:" in css
