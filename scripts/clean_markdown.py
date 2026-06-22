#!/usr/bin/env python3
"""Tidy Yarle's StandardMD output for Notion import + human review.

Two cosmetic fixes (Yarle quirks that make Notion import look broken):
1. Yarle appends note metadata as a 4-space-INDENTED block ("    Created at: …"),
   which Markdown renders as a code block. Move it to a clean blockquote under the
   title. Only the TRAILING contiguous indented block of known Evernote metadata keys
   is touched, so indented code inside a note body is left alone.
2. Yarle emits consecutive attachment links with no separation ("](a)[b](…)"),
   producing one giant run-on line. Put each link/image on its own line.

Idempotent. Usage: clean_markdown.py [WORKDIR]   (default ~/evernote-export)
"""
import sys, os, re, glob

work = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/evernote-export")
md_dir = os.path.join(work, "markdown")

# Known Evernote/Yarle metadata keys, indented by >=2 spaces (Yarle uses 4).
# Colon is optional: web clips emit "Source URL <url>" with NO colon, which otherwise
# breaks trailing-block detection and leaves the whole block as a code block.
META_RE = re.compile(
    r'^[ \t]{2,}(Created at|Updated at|Source URL|Source|Author|Location|'
    r'Latitude|Longitude|Altitude|Tags|Reminder)\s*:?\s*(.*)$')


def tidy(text):
    # Drop Yarle's "Tag(s): #..." block and the bare --- rules it wraps them in. Tags are
    # carried separately (from the ENEX); leaving this duplicates them and litters every
    # note with stray horizontal rules.
    text = re.sub(r'(?m)^-{3,}[ \t]*\n+Tag\(s\):[^\n]*\n+-{3,}[ \t]*\n?', '', text)
    lines = text.rstrip("\n").split("\n")

    # 1. Peel the TRAILING contiguous indented-metadata block.
    i = len(lines) - 1
    while i >= 0 and not lines[i].strip():
        i -= 1
    meta = []
    while i >= 0 and META_RE.match(lines[i]):
        k, v = META_RE.match(lines[i]).groups()
        meta.insert(0, (k.strip(), v.strip()))
        i -= 1
    body = "\n".join(lines[:i + 1]).rstrip()

    # 2. One link/image per line: split zero-gap adjacent links.
    body = re.sub(r'\)(!?\[)', r')\n\n\1', body)
    body = re.sub(r'\n{3,}', '\n\n', body)

    # 3. Re-insert metadata as a blockquote, just under the first H1 (else at top).
    if meta:
        quote = "> " + " · ".join(f"{k}: {v}" for k, v in meta if v)
        out_lines = body.split("\n")
        at = 0
        for n, ln in enumerate(out_lines):
            if ln.startswith("# "):
                at = n + 1
                break
        block = ["", quote] if at else [quote, ""]
        out_lines = out_lines[:at] + block + out_lines[at:]
        body = "\n".join(out_lines)
        body = re.sub(r'\n{3,}', '\n\n', body)

    return body.rstrip() + "\n"


def main():
    n = 0
    for md in glob.glob(os.path.join(md_dir, "**", "*.md"), recursive=True):
        if (os.sep + "_resources" + os.sep) in md:
            continue   # don't rewrite a .md file that is itself an attachment
        txt = open(md, encoding="utf-8").read()
        new = tidy(txt)
        if new != txt:
            open(md, "w", encoding="utf-8").write(new)
            n += 1
    print(f"Tidied {n} markdown file(s).")


if __name__ == "__main__":
    main()
