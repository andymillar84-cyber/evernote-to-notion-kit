#!/usr/bin/env python3
"""Tests for parse_for_notion.py — the ENEX+Markdown -> Notion manifest builder.

Run directly:  python3 test_parse_for_notion.py
Or pytest:     pytest test_parse_for_notion.py
"""
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "parse_for_notion.py")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from parse_for_notion import extract_number, parent_number, strip_body, print_plan


def test_extract_number_unit():
    assert extract_number("1.1.1 Pilbara") == "1.1.1"
    assert extract_number("1.1 Aussie Miners") == "1.1"
    assert extract_number("1 Lithium Sector") == "1"
    assert extract_number("1") == "1"
    assert extract_number("1.2 Battery") == "1.2"
    assert extract_number("Reverse Mentoring") == ""
    assert extract_number("2026 budget") == ""        # a year, not an outline index
    assert extract_number("2) Second item") == "2"


def test_parent_number_unit():
    assert parent_number("1.1.1") == "1.1"
    assert parent_number("1.1") == "1"
    assert parent_number("1") == ""
    assert parent_number("") == ""


def _note(title, created, updated, tags):
    tg = "".join(f"    <tag>{t}</tag>\n" for t in tags)
    return (f"  <note>\n    <title>{title}</title>\n"
            "    <content><![CDATA[<en-note></en-note>]]></content>\n"
            f"    <created>{created}</created>\n    <updated>{updated}</updated>\n"
            f"{tg}  </note>")


def _build(work):
    enex_dir, md_dir = os.path.join(work, "enex"), os.path.join(work, "markdown")
    os.makedirs(enex_dir)

    with open(os.path.join(enex_dir, "Projects.enex"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<en-export>\n'
                + _note("1.1 Strategy", "20260101T000000Z", "20260102T030405Z", ["planning", "q3"]) + "\n"
                + _note("1.1.1 Tactics", "20260103T000000Z", "20260103T000000Z", []) + "\n"
                + "</en-export>\n")
    with open(os.path.join(enex_dir, "Resources.enex"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<en-export>\n'
                + _note("Lithium facts", "20251231T000000Z", "20251231T000000Z", ["chemistry"]) + "\n"
                + "</en-export>\n")

    def md(nb, title, body):
        d = os.path.join(md_dir, nb)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{title}.md"), "w", encoding="utf-8") as f:
            f.write(body)

    def res(nb, resname, files):   # create a note's _resources/<x>.resources dir on disk
        d = os.path.join(md_dir, nb, "_resources", resname)
        os.makedirs(d, exist_ok=True)
        for fn in files:
            open(os.path.join(d, fn), "w").close()

    md("Projects", "1.1 Strategy",
       "# 1.1 Strategy\n\n> Created at: 2026-01-01 · Updated at: 2026-01-02\n\n"
       "Our strategy is to win.\n\n"
       "[my report.pdf](./_resources/1.1 Strategy.resources/my report.pdf)\n")
    res("Projects", "1.1 Strategy.resources", ["my report.pdf"])
    md("Projects", "1.1.1 Tactics", "# 1.1.1 Tactics\n\nDo the work.\n")
    md("Resources", "Lithium facts", "# Lithium facts\n\nLi is light.\n")
    # A note present in Markdown but NOT in any ENEX -> unmatched.
    md("Resources", "Orphan note", "# Orphan note\n\nNo metadata for me.\n")
    # A .md file that is actually an ATTACHMENT (lives under _resources) — must be ignored.
    # Put it in its OWN resources dir (not 1.1 Strategy's) so it doesn't inflate that note's
    # attachment listing.
    adir = os.path.join(md_dir, "Projects", "_resources", "1.1.1 Tactics.resources")
    os.makedirs(adir, exist_ok=True)
    with open(os.path.join(adir, "sample.md"), "w", encoding="utf-8") as f:
        f.write("# Not A Note\n\nI am an attachment.\n")


def _manifest(work):
    r = subprocess.run([sys.executable, SCRIPT, work], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.load(open(os.path.join(work, "notion_import_manifest.json"), encoding="utf-8"))


def _by_title(man, title):
    return next(r for r in man if r["title"] == title)


def test_numbers_and_parents():
    work = tempfile.mkdtemp(prefix="pfn-")
    _build(work)
    man = _manifest(work)
    s = _by_title(man, "1.1 Strategy")
    assert s["number"] == "1.1" and s["parent_number"] == "1", s
    t = _by_title(man, "1.1.1 Tactics")
    assert t["number"] == "1.1.1" and t["parent_number"] == "1.1", t
    lf = _by_title(man, "Lithium facts")
    assert lf["number"] == "" and lf["parent_number"] == "", lf


def test_metadata_from_enex():
    work = tempfile.mkdtemp(prefix="pfn-")
    _build(work)
    man = _manifest(work)
    s = _by_title(man, "1.1 Strategy")
    assert s["notebook"] == "Projects"
    assert s["tags"] == ["planning", "q3"], s
    assert s["created"] == "2026-01-01" and s["updated"] == "2026-01-02", s
    assert s["enex_matched"] is True


def test_body_strips_title_and_metadata_quote():
    work = tempfile.mkdtemp(prefix="pfn-")
    _build(work)
    s = _by_title(_manifest(work), "1.1 Strategy")
    assert "# 1.1 Strategy" not in s["body"], s["body"]
    assert "Created at:" not in s["body"], s["body"]            # metadata quote removed
    assert "Our strategy is to win." in s["body"], s["body"]    # real body kept


def test_attachments_from_disk_listing():
    work = tempfile.mkdtemp(prefix="pfn-")
    _build(work)
    s = _by_title(_manifest(work), "1.1 Strategy")
    assert s["attachments"] == ["my report.pdf"], s["attachments"]


def test_strip_body_removes_yarle_tag_block():
    body = ("# Title\n\n> Created at: 2026-01-01 · Updated at: 2026-01-02\n\n"
            "---\nTag(s): #investing #australia\n\n---\n\nReal body here.\n")
    out = strip_body(body)
    assert "Tag(s)" not in out, out
    assert "# Title" not in out and "Created at:" not in out, out
    assert out.strip() == "Real body here.", out   # %20 decoded


def test_unmatched_note_has_blank_metadata():
    work = tempfile.mkdtemp(prefix="pfn-")
    _build(work)
    o = _by_title(_manifest(work), "Orphan note")
    assert o["enex_matched"] is False
    assert o["tags"] == [] and o["created"] == "" and o["updated"] == ""


def test_md_attachment_under_resources_is_not_a_note():
    work = tempfile.mkdtemp(prefix="pfn-")
    _build(work)
    man = _manifest(work)
    titles = [r["title"] for r in man]
    assert "Not A Note" not in titles, titles
    assert all("_resources" not in r["notebook"] for r in man), [r["notebook"] for r in man]
    assert len(man) == 4, titles   # the 4 real notes, attachment excluded


def test_parenthesised_title_attachment():
    """Attachment extraction must survive parens in the .resources path ('Foo (AFR)')."""
    work = tempfile.mkdtemp(prefix="pfn-paren-")
    enex_dir, md_dir = os.path.join(work, "enex"), os.path.join(work, "markdown")
    os.makedirs(enex_dir)
    os.makedirs(os.path.join(md_dir, "Resources"))
    with open(os.path.join(enex_dir, "Resources.enex"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<en-export>\n'
                + _note("Reverse (AFR)", "20260101T000000Z", "20260101T000000Z", ["leadership"])
                + "\n</en-export>\n")
    with open(os.path.join(md_dir, "Resources", "Reverse (AFR).md"), "w", encoding="utf-8") as f:
        f.write("# Reverse (AFR)\n\n"
                "[afr-clip.txt](./_resources/Reverse_(AFR).resources/afr-clip.txt)\n")
    rd = os.path.join(md_dir, "Resources", "_resources", "Reverse_(AFR).resources")
    os.makedirs(rd)
    open(os.path.join(rd, "afr-clip.txt"), "w").close()
    r = _by_title(_manifest(work), "Reverse (AFR)")
    assert r["attachments"] == ["afr-clip.txt"], r["attachments"]
    assert r["tags"] == ["leadership"]


def test_dup_title_within_notebook_metadata_not_swapped():
    """Two same-titled notes in ONE notebook must keep their OWN tags/dates (not swapped)."""
    work = tempfile.mkdtemp(prefix="pfn-dup-")
    enex_dir, md_dir = os.path.join(work, "enex"), os.path.join(work, "markdown")
    os.makedirs(enex_dir)
    os.makedirs(os.path.join(md_dir, "Journal"))
    # ENEX document order: January note, then February note — both titled "Daily Log".
    with open(os.path.join(enex_dir, "Journal.enex"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<en-export>\n'
                + _note("Daily Log", "20260101T000000Z", "20260101T000000Z", ["january"]) + "\n"
                + _note("Daily Log", "20260201T000000Z", "20260201T000000Z", ["february"]) + "\n"
                + "</en-export>\n")
    # Yarle names the first occurrence "Daily Log.md", the second "Daily Log.1.md".
    with open(os.path.join(md_dir, "Journal", "Daily Log.md"), "w", encoding="utf-8") as f:
        f.write("# Daily Log\n\nEntry for January.\n")
    with open(os.path.join(md_dir, "Journal", "Daily Log.1.md"), "w", encoding="utf-8") as f:
        f.write("# Daily Log\n\nEntry for February.\n")
    man = _manifest(work)
    jan = next(r for r in man if "January" in r["body"])
    feb = next(r for r in man if "February" in r["body"])
    assert jan["tags"] == ["january"] and jan["created"] == "2026-01-01", jan
    assert feb["tags"] == ["february"] and feb["created"] == "2026-02-01", feb


def test_source_url_captured():
    """Web-clip source URL is carried into the manifest (preserved on the Procedure A path)."""
    work = tempfile.mkdtemp(prefix="pfn-src-")
    enex_dir, md_dir = os.path.join(work, "enex"), os.path.join(work, "markdown")
    os.makedirs(enex_dir)
    os.makedirs(os.path.join(md_dir, "Clips"))
    note_xml = ('<note><title>A Clip</title>'
                '<content><![CDATA[<en-note></en-note>]]></content>'
                '<created>20260101T000000Z</created><updated>20260101T000000Z</updated>'
                '<note-attributes><source-url>https://example.com/article</source-url></note-attributes>'
                '</note>')
    with open(os.path.join(enex_dir, "Clips.enex"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<en-export>\n' + note_xml + "\n</en-export>\n")
    with open(os.path.join(md_dir, "Clips", "A Clip.md"), "w", encoding="utf-8") as f:
        f.write("# A Clip\n\nClipped content.\n")
    r = _by_title(_manifest(work), "A Clip")
    assert r["source_url"] == "https://example.com/article", r


def test_print_plan_runs():
    import io
    import contextlib
    recs = [
        {"notebook": "Projects", "title": "1 Top", "number": "1"},
        {"notebook": "Projects", "title": "1.1 Child", "number": "1.1"},
        {"notebook": "Projects", "title": "Loose Note", "number": ""},
    ]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        print_plan(recs)
    out = buf.getvalue()
    assert "Notebook: Projects" in out, out
    assert "1 Top" in out and "1.1 Child" in out, out
    assert "(unnumbered" in out and "Loose Note" in out, out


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
