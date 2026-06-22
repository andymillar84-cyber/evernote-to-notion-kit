#!/usr/bin/env python3
"""Generate a realistic 'nasty' Evernote export (ENEX) to stress the whole pipeline.

Covers: a multi-branch 1.x/2.x numbering tree, rich text (bold/italic/headings/lists/
tables/code/blockquote), a web clip (source-url), image-heavy notes, an internal
note-to-note link (evernote:///), nested-style tags (underscore), special-character
titles (parens, colon, slash, emoji, unicode), duplicate titles across notebooks,
and ~30 notes across two notebooks (Projects + Resources) for scale.

Usage: make_nasty_corpus.py [OUTDIR]   (default ~/evernote-nasty) — writes OUTDIR/enex/*.enex
"""
import sys, os, base64, hashlib

# A valid 1x1 PNG (so image resources decode to real bytes).
PNG_1x1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def _resource_block(fname, mime, data):
    b64 = base64.b64encode(data).decode()
    h = hashlib.md5(data).hexdigest()
    block = (f"<resource><data encoding=\"base64\">{b64}</data><mime>{mime}</mime>"
             f"<resource-attributes><file-name>{fname}</file-name></resource-attributes></resource>")
    return h, block


def note(title, body_html, created="20260601T010000Z", updated="20260610T020000Z",
         tags=(), source_url=None, resources=()):
    media, res_blocks = "", ""
    for fname, mime, data in resources:
        h, block = _resource_block(fname, mime, data)
        res_blocks += block
        media += f'<div><en-media type="{mime}" hash="{h}"/></div>'
    enml = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">'
            f'<en-note>{body_html}{media}</en-note>')
    attrs = ""
    if source_url:
        attrs = f"<note-attributes><source>web.clip</source><source-url>{source_url}</source-url></note-attributes>"
    tagxml = "".join(f"<tag>{t}</tag>" for t in tags)
    return (f"<note><title>{title}</title><content><![CDATA[{enml}]]></content>"
            f"<created>{created}</created><updated>{updated}</updated>{attrs}{tagxml}{res_blocks}</note>")


def enex(notes):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">\n'
            '<en-export export-date="20260622T000000Z" application="Evernote">\n'
            + "\n".join(notes) + "\n</en-export>\n")


TABLE = ("<table><tr><td><b>Chemistry</b></td><td><b>Energy density</b></td><td><b>Cost</b></td></tr>"
         "<tr><td>LFP</td><td>Lower</td><td>Cheaper</td></tr>"
         "<tr><td>NMC</td><td>Higher</td><td>Pricier</td></tr></table>")
RICH = ("<h1>Heading</h1><div>Some <b>bold</b>, <i>italic</i>, and <u>underline</u>.</div>"
        "<ul><li>First</li><li>Second</li></ul><ol><li>One</li><li>Two</li></ol>"
        "<blockquote>A quoted insight.</blockquote><div><pre>code_block()\n  indented</pre></div>")


def projects():
    n = []
    n.append(note("1 Acme Consulting", f"<div>Bucket overview.</div>{RICH}",
                  tags=["Business", "Business_Acme"]))
    n.append(note("1.1 Client Onboarding", "<div>How we onboard new clients.</div>",
                  tags=["Business", "Process"]))
    n.append(note("1.1.1 Onboarding Checklist", f"<div>Checklist:</div>{TABLE}", tags=["Process"]))
    n.append(note("1.1.2 Welcome Email Template", "<div><pre>Hi {{name}},\nWelcome aboard.</pre></div>", tags=["Process"]))
    n.append(note("1.2 Lithium Shares Project",
                  '<div>See the research: <a href="evernote:///view/123/s1/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/">1.1.1 Pilbara Minerals (ASX:PLS)</a>.</div>',
                  tags=["Investing"]))
    n.append(note("1.2.1 Position Sizing", "<div>Risk <b>2%</b> per position.</div><ul><li>Stop loss</li><li>Trim winners</li></ul>", tags=["Investing"]))
    n.append(note("2 Globex Health", "<div>Healthcare client.</div>", tags=["Business", "Health"]))
    n.append(note("2.1 Booking API Integration", "<div>API notes.</div><pre>GET /patients</pre>", tags=["Tech"]))
    n.append(note("2.2 Real Code Block",
                  '<div style="--en-codeblock:true;box-sizing:border-box;padding:8px;">'
                  '<div>def hello():</div><div>    return 1</div></div>', tags=["Tech"]))
    n.append(note("Meeting Notes (2026-06-15)", "<div>Discussed Q3 roadmap.</div>", tags=["Business"]))
    n.append(note("Ideas / Someday", "<div>Slash in the title on purpose.</div>", tags=[]))
    return n


def resources():
    n = []
    n.append(note("1 Lithium Sector", "<div>Investment thesis overview.</div>", tags=["Investing"]))
    n.append(note("1.1 Australian Miners", "<div>Key ASX names.</div>", tags=["Investing", "Investing_Australia"]))
    n.append(note("1.1.1 Pilbara Minerals (ASX:PLS)",
                  "<div>Pilgangoora project. Two charts:</div>", tags=["Investing", "stocks"],
                  resources=[("chart1.png", "image/png", PNG_1x1),
                             ("chart2.png", "image/png", PNG_1x1 + b"\x00")]))   # distinct bytes
    n.append(note("1.1.2 IGO Ltd", "<div>Nickel + lithium.</div>", tags=["Investing"]))
    n.append(note("1.2 Battery Chemistry", f"<div>Comparison:</div>{TABLE}", tags=["chemistry"]))
    n.append(note("2 Leadership", "<div>Leadership resources.</div>", tags=["Leadership"]))
    n.append(note("2.1 Reverse Mentoring (AFR)", "<div>Clipped article.</div>",
                  tags=["Leadership"], source_url="https://www.afr.com/work-and-careers/reverse-mentoring",
                  resources=[("afr-clip.txt", "text/plain", b"AFR reverse mentoring clip")]))
    n.append(note("2.2 Radical Candor", f"<div>Care personally, challenge directly.</div><blockquote>Be direct.</blockquote>", tags=["Leadership"]))
    n.append(note("Web Clip — TechCrunch on AI", "<div><h2>TechCrunch</h2><p>AI funding hits record.</p></div>",
                  tags=["AI"], source_url="https://techcrunch.com/ai-funding"))
    n.append(note("Café Résumé 日本語ノート", "<div>Unicode title test. 日本語の本文。</div>", tags=["misc"]))
    n.append(note("Recipe: Tacos (spicy!)", "<div>Colon, parens, bang in the title.</div>", tags=["food"]))
    n.append(note("🚀 Launch Plan", "<div>Emoji title.</div>", tags=["Business"]))
    n.append(note("Linked Note A",
                  '<div>Link to <a href="evernote:///view/123/s1/ffffffff-1111-2222-3333-444444444444/ffffffff-1111-2222-3333-444444444444/">Linked Note B</a>.</div>', tags=["misc"]))
    n.append(note("Linked Note B", "<div>I am the target of an internal link.</div>", tags=["misc"]))
    # Two notes with the SAME title in ONE notebook (Yarle -> "Daily Log.md" + "Daily Log.1.md");
    # their ENEX metadata (tags/dates) must NOT get swapped.
    n.append(note("Daily Log", "<div>January entry.</div>", "20260110T010000Z", "20260110T020000Z", ["january"]))
    n.append(note("Daily Log", "<div>February entry.</div>", "20260210T010000Z", "20260210T020000Z", ["february"]))
    # Duplicate title that also exists in Projects ("Meeting Notes (2026-06-15)") to test cross-notebook.
    n.append(note("Meeting Notes (2026-06-15)", "<div>A different meeting, same title, different notebook.</div>", tags=["misc"]))
    # Unbalanced paren in the title -> unbalanced "(" in the .resources folder (regex can't parse it).
    n.append(note("Draft (work in progress", "<div>WIP note with an attachment.</div>", tags=["misc"],
                  resources=[("wip.txt", "text/plain", b"work in progress content")]))
    # Filler for scale.
    for i in range(1, 11):
        n.append(note(f"3.{i} Misc Resource {i}", f"<div>Filler note {i} with a <b>bold</b> word.</div>", tags=["misc"]))
    return n


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/evernote-nasty")
    enex_dir = os.path.join(out, "enex")
    os.makedirs(enex_dir, exist_ok=True)
    p, r = projects(), resources()
    with open(os.path.join(enex_dir, "Projects.enex"), "w", encoding="utf-8") as f:
        f.write(enex(p))
    with open(os.path.join(enex_dir, "Resources.enex"), "w", encoding="utf-8") as f:
        f.write(enex(r))
    print(f"Wrote {len(p)} Projects + {len(r)} Resources = {len(p)+len(r)} notes -> {enex_dir}")


if __name__ == "__main__":
    main()
