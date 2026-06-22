#!/usr/bin/env python3
"""Build a structured Notion import manifest from the converted export.

Combines the two sources at their strengths:
  • metadata  ← the authoritative ENEX (notebook, tags, created/updated dates)
  • body text ← Yarle's clean Markdown (matched to the ENEX note by notebook + title)

Emits `<work>/notion_import_manifest.json`: one record per note with everything the
agent needs to create the Notion page/row — so the actual Notion write (which depends
on the user's connector) stays a thin, deterministic mapping with no guesswork.

Record fields:
  notebook        source notebook (folder / ENEX file)
  title           note title (the Markdown H1, verbatim)
  number          leading "1.1.1"-style hierarchy number from the title (or "")
  parent_number   number with its last segment dropped ("1.1.1" -> "1.1"; "" if top level)
  tags            list of Evernote tags (from the ENEX)
  created         ISO date "YYYY-MM-DD" (from the ENEX) or ""
  updated         ISO date "YYYY-MM-DD" (from the ENEX) or ""
  source_url      web-clip source URL (from the ENEX) or ""
  markdown_path   path to the note's Markdown file (agent reads it for the body)
  body            the Markdown body (title + metadata-quote stripped) — ready for Notion
  attachments     real attachment filenames referenced by the note
  enex_matched    True if ENEX metadata was found for this note

Usage: parse_for_notion.py [WORKDIR] [--plan]   (default ~/evernote-export)
       --plan also prints the note tree (by notebook + number) so the user can review
       the proposed Notion structure BEFORE anything is written.
"""
import sys, os, re, glob, json
import xml.etree.ElementTree as ET


def iso_date(enex_ts):
    # ENEX timestamps look like 20260622T011500Z
    m = re.match(r'(\d{4})(\d{2})(\d{2})', enex_ts or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


def extract_number(title):
    t = title.strip()
    m = re.match(r'^(\d+(?:\.\d+)+)(?=\s|$|[^\d.])', t)   # dotted hierarchy: 1.1, 1.1.1
    if m:
        return m.group(1)
    m = re.match(r'^(\d{1,2})(?=[\s.):\-]|$)', t)          # short top-level index: "1", "1 Foo", "2)"
    if m:
        return m.group(1)
    return ""                                             # rejects years etc. ("2026 budget")


def parent_number(number):
    return number.rsplit(".", 1)[0] if "." in number else ""


def strip_body(text):
    out = []
    seen_h1 = False
    for ln in text.split("\n"):
        if not seen_h1 and ln.startswith("# "):
            seen_h1 = True
            continue
        if re.match(r'^> (Created at|Updated at)', ln):   # the quote clean_markdown.py adds
            continue
        out.append(ln)
    body = "\n".join(out)
    # Drop Yarle's "Tag(s): #..." block + the bare `---` rules it wraps around them. Tags
    # already come authoritatively from the ENEX (and Procedure A re-renders them), so leaving
    # this in would duplicate the tags and litter every note with stray horizontal rules.
    body = re.sub(r'(?m)^-{3,}[ \t]*\n+Tag\(s\):[^\n]*\n+-{3,}[ \t]*\n?', '', body)
    body = re.sub(r'(?m)^Tag\(s\):[^\n]*\n?', '', body)   # any residual bare Tag(s) line
    return body.strip() + "\n"


def build_enex_index(enex_dir):
    # (notebook, title) -> [ {tags, created, updated}, ... ]  (list disambiguates dup titles)
    index = {}
    for enex in sorted(glob.glob(os.path.join(enex_dir, "*.enex"))):
        notebook = os.path.splitext(os.path.basename(enex))[0]
        try:
            root = ET.parse(enex).getroot()
        except ET.ParseError:
            continue
        for note in root.iter("note"):
            title = (note.findtext("title") or "").strip()
            tags = [t.text.strip() for t in note.findall("tag") if t.text and t.text.strip()]
            attrs = note.find("note-attributes")
            source_url = (attrs.findtext("source-url") if attrs is not None else "") or ""
            index.setdefault((notebook, title), []).append({
                "tags": tags,
                "created": iso_date(note.findtext("created")),
                "updated": iso_date(note.findtext("updated")),
                "source_url": source_url.strip(),
            })
    return index


def _md_sort_key(md):
    # Visit Yarle's duplicate-title files in the order Yarle wrote them — bare "Note.md"
    # BEFORE "Note.1.md", "Note.2.md" — so positional pairing with ENEX (document order)
    # lines up. Plain sorted() puts ".1" before ".md" and swaps their metadata.
    d = os.path.dirname(md)
    stem = os.path.basename(md)[:-3] if md.endswith(".md") else os.path.basename(md)
    m = re.match(r'^(.*)\.(\d+)$', stem)
    return (d, m.group(1), int(m.group(2))) if m else (d, stem, -1)


def build_manifest(work):
    enex_index = build_enex_index(os.path.join(work, "enex"))
    md_dir = os.path.join(work, "markdown")
    records = []
    title_use = {}
    for md in sorted(glob.glob(os.path.join(md_dir, "**", "*.md"), recursive=True), key=_md_sort_key):
        if (os.sep + "_resources" + os.sep) in md:
            continue   # a .md file that is itself an attachment, not a note
        text = open(md, encoding="utf-8").read()
        m = re.search(r'^# (.+)$', text, re.MULTILINE)
        title = m.group(1).strip() if m else os.path.splitext(os.path.basename(md))[0]
        notebook = os.path.basename(os.path.dirname(md))

        meta_list = enex_index.get((notebook, title), [])
        idx = title_use.get((notebook, title), 0)
        meta = meta_list[idx] if idx < len(meta_list) else (meta_list[0] if meta_list else None)
        title_use[(notebook, title)] = idx + 1

        number = extract_number(title)
        # Attachments: list the note's `_resources/<x>.resources` dir(s) on disk directly —
        # authoritative and regex-free. The dir name is read up to the fixed ".resources/"
        # delimiter (robust to parens/brackets in titles), then real files are listed from
        # disk, so nothing is missed even if Yarle mangled a link.
        attachments = []
        for resdir_name in dict.fromkeys(re.findall(r'_resources/(.+?\.resources)/', text)):
            d = os.path.join(os.path.dirname(md), "_resources", resdir_name)
            if os.path.isdir(d):
                attachments += sorted(f for f in os.listdir(d)
                                      if os.path.isfile(os.path.join(d, f)))

        records.append({
            "notebook": notebook,
            "title": title,
            "number": number,
            "parent_number": parent_number(number),
            "tags": meta["tags"] if meta else [],
            "created": meta["created"] if meta else "",
            "updated": meta["updated"] if meta else "",
            "source_url": meta["source_url"] if meta else "",
            "markdown_path": os.path.relpath(md, work),
            "body": strip_body(text),
            "attachments": attachments,
            "enex_matched": meta is not None,
        })
    return records


def _num_key(number):
    return [int(p) for p in number.split(".")] if number else [10 ** 9]


def print_plan(records):
    """Show the proposed Notion tree (by notebook + number) for human review before any write."""
    by_nb = {}
    for r in records:
        by_nb.setdefault(r["notebook"], []).append(r)
    print("\nPLAN — pages that WOULD be created in Notion (review before approving):\n")
    for nb in sorted(by_nb):
        rows = by_nb[nb]
        present = {r["number"] for r in rows if r["number"]}
        numbered = sorted((r for r in rows if r["number"]), key=lambda r: _num_key(r["number"]))
        unnumbered = [r for r in rows if not r["number"]]
        print(f"Notebook: {nb}  ({len(rows)} note(s))")
        for r in numbered:
            # Indent only as deep as the chain of EXISTING ancestors — matches the write
            # logic (a note whose parent number is absent goes directly under the bucket).
            depth, n = 0, r["number"]
            while "." in n:
                n = n.rsplit(".", 1)[0]
                if n not in present:
                    break
                depth += 1
            print(f"  {'  ' * depth}{r['title'][:72]}")
        if unnumbered:
            print("  (unnumbered — placed directly under the bucket)")
            for r in unnumbered:
                print(f"    {r['title'][:72]}")
        print()
    print("Numbered notes nest under their parent number; top-level + unnumbered notes sit directly")
    print("under the bucket you assign to each notebook. Confirm the bucket mapping before any write.")


def main():
    argv = sys.argv[1:]
    plan = "--plan" in argv
    positional = [a for a in argv if not a.startswith("--")]
    work = positional[0] if positional else os.path.expanduser("~/evernote-export")
    records = build_manifest(work)
    out_path = os.path.join(work, "notion_import_manifest.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    notebooks = sorted({r["notebook"] for r in records})
    all_tags = sorted({t for r in records for t in r["tags"]})
    numbered = sum(1 for r in records if r["number"])
    unmatched = sum(1 for r in records if not r["enex_matched"])
    print(f"Manifest: {len(records)} note(s) across {len(notebooks)} notebook(s) -> {out_path}")
    print(f"  notebooks: {', '.join(notebooks) if notebooks else '(none)'}")
    print(f"  with hierarchy number: {numbered} | distinct tags: {len(all_tags)} | ENEX-unmatched: {unmatched}")
    if unmatched:
        sys.stderr.write(f"NOTE: {unmatched} note(s) had no ENEX metadata match "
                         "(tags/dates will be blank for them).\n")
    if plan:
        print_plan(records)


if __name__ == "__main__":
    main()
