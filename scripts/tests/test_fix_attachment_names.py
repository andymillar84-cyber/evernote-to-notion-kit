#!/usr/bin/env python3
"""Regression tests for fix_attachment_names.py.

Headline case (#11): two notebooks each hold a note with the SAME title ("Inbox"),
so Yarle gives both the same .resources folder name AND the same placeholder name
(unknown_filename.0.pdf) — but the attachments have different content and different
real names. A global rename map + blind global string-replace cross-links them.
The fix must scope renames + link-rewrites per notebook.

Also covers: link LABEL is fixed (not just the target), unicode filename, spaces
(URL-encoded in the target), same-real-name dedup, idempotency.

Run directly:  python3 test_fix_attachment_names.py
Or pytest:     pytest test_fix_attachment_names.py
"""
import base64
import hashlib
import os
import re
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "fix_attachment_names.py")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _enex(notes) -> str:
    blocks = []
    for title, resources in notes:
        res_xml = []
        for data, mime, real in resources:
            res_xml.append(
                "    <resource>\n"
                f"      <data encoding=\"base64\">{_b64(data)}</data>\n"
                f"      <mime>{mime}</mime>\n"
                "      <resource-attributes>"
                f"<file-name>{real}</file-name></resource-attributes>\n"
                "    </resource>")
        blocks.append(
            "  <note>\n"
            f"    <title>{title}</title>\n"
            "    <content><![CDATA[<en-note></en-note>]]></content>\n"
            + "\n".join(res_xml) + "\n  </note>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<en-export>\n'
            + "\n".join(blocks) + "\n</en-export>\n")


def _build_corpus(work):
    enex_dir = os.path.join(work, "enex")
    md_dir = os.path.join(work, "markdown")
    os.makedirs(enex_dir, exist_ok=True)

    A = b"PROJECTS-INBOX-PDF-AAAA"
    B = b"RESOURCES-INBOX-PDF-BBBB"
    C = b"MIXED-UNICODE-TXT-CCCC"
    D = b"MIXED-PHOTO-ONE-DDDD"
    E = b"MIXED-PHOTO-TWO-EEEE"     # same real name as D -> dedup to photo.1.jpg
    F = b"MIXED-SPACEY-PDF-FFFF"    # real name has a space -> target must %20-encode

    with open(os.path.join(enex_dir, "Projects.enex"), "w", encoding="utf-8") as f:
        f.write(_enex([("Inbox", [(A, "application/pdf", "report.pdf")])]))
    with open(os.path.join(enex_dir, "Resources.enex"), "w", encoding="utf-8") as f:
        f.write(_enex([("Inbox", [(B, "application/pdf", "summary.pdf")])]))
    with open(os.path.join(enex_dir, "Mixed.enex"), "w", encoding="utf-8") as f:
        f.write(_enex([("Stuff", [
            (C, "text/plain", "café_résumé_日本語.txt"),
            (D, "image/jpeg", "photo.jpg"),
            (E, "image/jpeg", "photo.jpg"),
            (F, "application/pdf", "my big report.pdf"),
        ])]))

    # Yarle's real convention: link LABEL is a placeholder that often differs from the
    # file/target basename (e.g. label "unknown_filename.pdf", file "unknown_filename.0.pdf").
    def write_md(nb, note, links):  # links: [(label, target), ...]
        nb_dir = os.path.join(md_dir, nb)
        os.makedirs(nb_dir, exist_ok=True)
        body = f"# {note}\n\n" + "\n\n".join(f"[{lbl}]({t})" for lbl, t in links) + "\n"
        with open(os.path.join(nb_dir, f"{note}.md"), "w", encoding="utf-8") as f:
            f.write(body)

    def write_res(nb, note, files):
        d = os.path.join(md_dir, nb, "_resources", f"{note}.resources")
        os.makedirs(d, exist_ok=True)
        for name, data in files:
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)

    write_md("Projects", "Inbox",
             [("unknown_filename.pdf", "_resources/Inbox.resources/unknown_filename.0.pdf")])
    write_res("Projects", "Inbox", [("unknown_filename.0.pdf", A)])

    write_md("Resources", "Inbox",
             [("unknown_filename.pdf", "_resources/Inbox.resources/unknown_filename.0.pdf")])
    write_res("Resources", "Inbox", [("unknown_filename.0.pdf", B)])

    write_md("Mixed", "Stuff", [
        ("unknown_filename.txt", "_resources/Stuff.resources/unknown_filename.0.txt"),
        ("unknown_filename.1.jpg", "_resources/Stuff.resources/unknown_filename.1.jpg"),
        ("unknown_filename.2.jpg", "_resources/Stuff.resources/unknown_filename.2.jpg"),
        ("unknown_filename.3.pdf", "_resources/Stuff.resources/unknown_filename.3.pdf"),
    ])
    write_res("Mixed", "Stuff", [
        ("unknown_filename.0.txt", C),
        ("unknown_filename.1.jpg", D),
        ("unknown_filename.2.jpg", E),
        ("unknown_filename.3.pdf", F),
    ])
    return md_dir, {"A": A, "B": B, "C": C, "D": D, "E": E, "F": F}


def _links(md_path):
    txt = open(md_path, encoding="utf-8").read()
    # balanced-paren aware, so targets like "Reverse_(AFR).resources/..." parse whole
    return re.findall(r'!?\[([^\]]*)\]\(((?:[^()]|\([^()]*\))*)\)', txt)   # [(label, target), ...]


def _md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def _run():
    work = tempfile.mkdtemp(prefix="enfix-")
    md_dir, blob = _build_corpus(work)
    res = subprocess.run([sys.executable, SCRIPT, work], capture_output=True, text=True)
    assert res.returncode == 0, f"script failed:\n{res.stderr}"
    return md_dir, blob


def test_no_cross_notebook_mislink():
    """Each notebook's note links to ITS OWN attachment — label AND target."""
    md_dir, blob = _run()

    proj = _links(os.path.join(md_dir, "Projects", "Inbox.md"))
    assert proj == [("report.pdf", "_resources/Inbox.resources/report.pdf")], proj

    reso = _links(os.path.join(md_dir, "Resources", "Inbox.md"))
    # The bug rewrote this to report.pdf; correct is summary.pdf.
    assert reso == [("summary.pdf", "_resources/Inbox.resources/summary.pdf")], reso

    pr = os.path.join(md_dir, "Projects", "_resources", "Inbox.resources", "report.pdf")
    su = os.path.join(md_dir, "Resources", "_resources", "Inbox.resources", "summary.pdf")
    assert os.path.isfile(pr) and _md5(pr) == hashlib.md5(blob["A"]).hexdigest()
    assert os.path.isfile(su) and _md5(su) == hashlib.md5(blob["B"]).hexdigest()


def test_label_is_fixed_not_just_target():
    """Yarle's placeholder LABEL must be replaced with the real name, not left dangling."""
    md_dir, _ = _run()
    for lbl, tgt in _links(os.path.join(md_dir, "Mixed", "Stuff.md")):
        assert not lbl.startswith("unknown_filename"), f"label not fixed: {lbl} -> {tgt}"


def test_unicode_dedup_and_spaces():
    md_dir, blob = _run()
    base = os.path.join(md_dir, "Mixed", "_resources", "Stuff.resources")
    assert os.path.isfile(os.path.join(base, "café_résumé_日本語.txt"))
    assert os.path.isfile(os.path.join(base, "photo.jpg"))
    assert os.path.isfile(os.path.join(base, "photo.1.jpg"))
    assert os.path.isfile(os.path.join(base, "my big report.pdf"))   # literal space on disk

    links = dict(_links(os.path.join(md_dir, "Mixed", "Stuff.md")))   # label -> target
    targets = list(links.values())
    assert "_resources/Stuff.resources/café_résumé_日本語.txt" in targets, targets
    assert "_resources/Stuff.resources/photo.jpg" in targets, targets
    assert "_resources/Stuff.resources/photo.1.jpg" in targets, targets
    # space encoded in the TARGET, but the human-readable LABEL keeps the real space.
    assert "_resources/Stuff.resources/my%20big%20report.pdf" in targets, targets
    assert "my big report.pdf" in links, links


def test_idempotent():
    work = tempfile.mkdtemp(prefix="enfix-idem-")
    md_dir, _ = _build_corpus(work)
    outs = []
    for _ in range(2):
        r = subprocess.run([sys.executable, SCRIPT, work], capture_output=True, text=True)
        outs.append(r.stdout.strip())
    assert "Restored 6" in outs[0], outs[0]
    assert "Restored 0" in outs[1], outs[1]     # second run changes nothing
    base = os.path.join(md_dir, "Mixed", "_resources", "Stuff.resources")
    assert sorted(os.listdir(base)) == sorted(
        ["café_résumé_日本語.txt", "photo.jpg", "photo.1.jpg", "my big report.pdf"])


def test_balanced_parens_in_title():
    """A note titled 'Reverse (AFR)' -> '(AFR)' in the .resources path must still relink."""
    work = tempfile.mkdtemp(prefix="enfix-paren-")
    enex_dir, md_dir = os.path.join(work, "enex"), os.path.join(work, "markdown")
    os.makedirs(enex_dir)
    G = b"AFR-CLIP-CONTENT"
    with open(os.path.join(enex_dir, "Clips.enex"), "w", encoding="utf-8") as f:
        f.write(_enex([("Reverse (AFR)", [(G, "text/plain", "afr-clip.txt")])]))
    nb = os.path.join(md_dir, "Clips")
    res = os.path.join(nb, "_resources", "Reverse_(AFR).resources")
    os.makedirs(res)
    with open(os.path.join(res, "unknown_filename.0.txt"), "wb") as f:
        f.write(G)
    with open(os.path.join(nb, "Reverse (AFR).md"), "w", encoding="utf-8") as f:
        f.write("# Reverse (AFR)\n\n"
                "[unknown_filename.txt](_resources/Reverse_(AFR).resources/unknown_filename.0.txt)\n")
    r = subprocess.run([sys.executable, SCRIPT, work], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    links = _links(os.path.join(nb, "Reverse (AFR).md"))
    assert links == [("afr-clip.txt", "_resources/Reverse_(AFR).resources/afr-clip.txt")], links
    assert os.path.isfile(os.path.join(res, "afr-clip.txt"))


def test_unbalanced_parens_in_title():
    """UNBALANCED/nested parens in the .resources path must STILL relink (literal replace,
    not the balanced-paren regex which can't parse them — this was a silent data-loss bug)."""
    work = tempfile.mkdtemp(prefix="enfix-unbal-")
    enex_dir, md_dir = os.path.join(work, "enex"), os.path.join(work, "markdown")
    os.makedirs(enex_dir)
    G = b"DRAFT-CLIP-CONTENT"
    with open(os.path.join(enex_dir, "Notes.enex"), "w", encoding="utf-8") as f:
        f.write(_enex([("Meeting (draft", [(G, "text/plain", "draft.txt")])]))
    nb = os.path.join(md_dir, "Notes")
    res = os.path.join(nb, "_resources", "Meeting_(draft.resources")   # unbalanced "("
    os.makedirs(res)
    with open(os.path.join(res, "unknown_filename.0.txt"), "wb") as f:
        f.write(G)
    with open(os.path.join(nb, "Meeting (draft.md"), "w", encoding="utf-8") as f:
        f.write("# Meeting (draft\n\n"
                "[unknown_filename.txt](_resources/Meeting_(draft.resources/unknown_filename.0.txt)\n")
    r = subprocess.run([sys.executable, SCRIPT, work], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    txt = open(os.path.join(nb, "Meeting (draft.md"), encoding="utf-8").read()
    # BOTH label and target are fixed (literal needle keying handles the unbalanced paren).
    assert "[draft.txt](_resources/Meeting_(draft.resources/draft.txt)" in txt, txt
    assert "unknown_filename" not in txt, txt                             # no placeholder left
    assert os.path.isfile(os.path.join(res, "draft.txt"))                 # file restored
    assert "WARNING" not in r.stderr, r.stderr                            # not reported as orphan


def test_link_has_single_closing_paren():
    """Regression: the rewrite must not leave a doubled ')'. The pattern consumed the
    target path but not the link's closing paren, while the replacement emitted its own —
    so every restored link came out as `](target))`. The _links() helper parses past the
    stray paren, which is why the other tests never caught it; assert on the raw text."""
    md_dir, _ = _run()
    for nb, note in [("Projects", "Inbox"), ("Resources", "Inbox"), ("Mixed", "Stuff")]:
        txt = open(os.path.join(md_dir, nb, f"{note}.md"), encoding="utf-8").read()
        assert "))" not in txt, f"{nb}/{note} has a doubled closing paren: {txt!r}"
        assert "unknown_filename" not in txt, txt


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
