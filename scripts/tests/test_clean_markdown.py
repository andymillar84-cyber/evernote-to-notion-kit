#!/usr/bin/env python3
"""Tests for clean_markdown.tidy().

Run directly:  python3 test_clean_markdown.py
Or pytest:     pytest test_clean_markdown.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from clean_markdown import tidy


def test_metadata_becomes_blockquote_not_codeblock():
    src = (
        "# stuuf\n\n"
        "[a.txt](./_resources/stuuf.resources/a.txt)\n\n"
        "    Created at: 2026-06-22\n"
        "    Updated at: 2026-06-23\n"
    )
    out = tidy(src)
    assert "    Created at:" not in out, out          # no indented code block
    assert "> Created at: 2026-06-22 · Updated at: 2026-06-23" in out, out
    # blockquote sits directly under the H1
    lines = out.split("\n")
    assert lines[0] == "# stuuf"
    assert any(l.startswith("> Created at:") for l in lines[:4]), out


def test_run_together_links_split_one_per_line():
    src = (
        "# n\n\n"
        "[b.bin](./_resources/n.resources/b.bin)[c.txt](./_resources/n.resources/c.txt)"
        "![p.gif](./_resources/n.resources/p.gif)\n"
    )
    out = tidy(src)
    assert ")[" not in out, out      # no link butted against link
    assert ")![" not in out, out     # no link butted against image
    # three separate link lines
    link_lines = [l for l in out.split("\n") if l.strip().startswith(("[", "!["))]
    assert len(link_lines) == 3, link_lines


def test_idempotent():
    src = (
        "# t\n\n"
        "[x](./_resources/t.resources/x)[y](./_resources/t.resources/y)\n\n"
        "    Created at: 2026-01-01\n    Updated at: 2026-01-02\n"
    )
    once = tidy(src)
    twice = tidy(once)
    assert once == twice, f"not idempotent:\n--once--\n{once}\n--twice--\n{twice}"


def test_midbody_indented_code_is_not_eaten():
    """An indented block in the MIDDLE of the body must not be mistaken for metadata."""
    src = (
        "# code note\n\n"
        "Example config:\n\n"
        "    Created at: not-really-metadata\n"   # indented, but NOT trailing
        "    Author: also-not\n\n"
        "Some trailing prose.\n"
    )
    out = tidy(src)
    # Because it isn't the trailing block, it stays as-is (still indented in body).
    assert "    Created at: not-really-metadata" in out, out
    assert "> Created at:" not in out, out


def test_note_without_metadata_or_runons_is_stable():
    src = "# plain\n\nJust a paragraph.\n"
    assert tidy(src) == src


def test_strips_yarle_tag_block():
    src = ("# n\n\n---\nTag(s): #investing #australia\n\n---\n\nBody text.\n")
    out = tidy(src)
    assert "Tag(s)" not in out, out
    assert "---" not in out, out
    assert "Body text." in out


def test_webclip_source_url_metadata_no_colon():
    """Web clips emit 'Source URL <url>' (no colon) — must still leave the code block."""
    src = ("# Clip\n\nSome body.\n\n"
           "    Created at: 2026-06-01\n"
           "    Updated at: 2026-06-10\n"
           "    Source URL https://example.com/x\n")
    out = tidy(src)
    assert "    Created at:" not in out, out          # no indented code block left
    assert "    Source URL" not in out, out
    assert out.split("\n")[0] == "# Clip"
    assert any(l.startswith("> Created at:") and "Source URL" in l for l in out.split("\n")), out


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except AssertionError as e:
                failures += 1
                print(f"FAIL  {name}: {e}")
            except Exception as e:
                failures += 1
                print(f"ERROR {name}: {type(e).__name__}: {e}")
    sys.exit(1 if failures else 0)
