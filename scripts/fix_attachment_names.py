#!/usr/bin/env python3
"""Restore real attachment filenames after Yarle.

Yarle writes every Evernote attachment as `unknown_filename.N.ext` (it can't read
the name out of evernote-backup's ENEX). The real names DO live in the source ENEX
(`<resource-attributes><file-name>`). This matches each extracted file to its ENEX
resource by MD5 (file bytes == decoded base64 `<data>`), renames it to the real
name, and fixes the links in the generated .md files. Idempotent.

Usage: fix_attachment_names.py [WORKDIR]   (default ~/evernote-export)
"""
import sys, os, re, glob, base64, hashlib
import xml.etree.ElementTree as ET

work = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/evernote-export")
enex_dir = os.path.join(work, "enex")
md_dir = os.path.join(work, "markdown")

# 1. md5(content) -> original filename, from every ENEX resource
md5_to_name = {}
for enex in glob.glob(os.path.join(enex_dir, "*.enex")):
    try:
        root = ET.parse(enex).getroot()
    except ET.ParseError:
        continue
    for res in root.iter("resource"):
        ra = res.find("resource-attributes")
        fname = ra.findtext("file-name") if ra is not None else None
        data = res.findtext("data")
        if not fname or not data:
            continue
        try:
            md5 = hashlib.md5(base64.b64decode("".join(data.split()))).hexdigest()
        except Exception:
            continue
        md5_to_name.setdefault(md5, os.path.basename(fname.strip()))

# 2. Group every _resources/<note>.resources dir under its notebook root.
# Renames and link-rewrites MUST stay scoped to one notebook: two notebooks can hold
# notes with the same title, giving identical .resources folder names AND identical
# Yarle placeholders (unknown_filename.0.ext) for different files. A global map would
# cross-link them.
notebooks = {}  # notebook_root -> [resdir, ...]
sep = os.sep
for resdir in glob.glob(os.path.join(md_dir, "**", "_resources", "*"), recursive=True):
    if not os.path.isdir(resdir):
        continue
    nb_root = resdir.split(sep + "_resources" + sep)[0]
    notebooks.setdefault(nb_root, []).append(resdir)

total = 0
placeholders_seen = 0
for nb_root, resdirs in notebooks.items():
    # (resource-link-subpath, old_basename) -> new_basename, scoped to THIS notebook
    renames = {}
    for resdir in resdirs:
        rel = os.path.relpath(resdir, nb_root).replace(sep, "/")  # _resources/<note>.resources
        used = set()
        # os.listdir (not glob) — a glob pattern would treat [ ] * ? in the .resources
        # folder name as wildcards and silently skip that note's attachment.
        for path in sorted(os.path.join(resdir, f) for f in os.listdir(resdir)):
            if not os.path.isfile(path):
                continue
            old = os.path.basename(path)
            # Only Yarle's placeholders need fixing. Skipping already-named files
            # makes a re-run a safe no-op (no re-dedup, no clobber) and leaves any
            # attachment Yarle could already name untouched.
            if not old.startswith("unknown_filename"):
                continue
            placeholders_seen += 1
            with open(path, "rb") as f:
                md5 = hashlib.md5(f.read()).hexdigest()
            real = md5_to_name.get(md5)
            if not real or real == old:
                continue
            target = real
            stem, ext = os.path.splitext(real)
            i = 1
            while target in used or os.path.exists(os.path.join(resdir, target)):
                target = f"{stem}.{i}{ext}"
                i += 1
            os.rename(path, os.path.join(resdir, target))
            used.add(target)
            renames[(rel, old)] = target
            total += 1
    if not renames:
        continue

    # 3. Rewrite links in THIS notebook's .md files. For each renamed file, fix the placeholder
    # LABEL and the TARGET together, keyed off the LITERAL `rel/old` needle (regex-escaped), so
    # UNBALANCED or nested parens in the .resources path (e.g. "Meeting (draft" ->
    # "Meeting_(draft.resources") can't defeat it — a regex that tried to parse the target's
    # parens would silently leave those links dangling while the file was renamed on disk. A
    # literal fallback catches any target occurrence whose label wasn't a placeholder. Track
    # references so a renamed-but-unlinked attachment is reported, never silently orphaned.
    targets = [(rel + "/" + old, rel + "/" + new.replace(" ", "%20"), new)
               for (rel, old), new in renames.items()]
    referenced = set()
    for md in glob.glob(os.path.join(nb_root, "**", "*.md"), recursive=True):
        if (os.sep + "_resources" + os.sep) in md:
            continue   # skip .md files that are themselves attachments
        txt = open(md, encoding="utf-8").read()
        out = txt
        for needle, repl, new in targets:
            # Consume the link's closing ')' too (trailing \)) — the replacement re-adds it,
            # so without this the original paren was left behind as a doubled '))'.
            pat = re.compile(r'(!?)\[unknown_filename[^\]]*\]\((\.?/?)' + re.escape(needle) + r'\)')
            out, n = pat.subn(lambda m, new=new, repl=repl: f"{m.group(1)}[{new}]({m.group(2)}{repl})", out)
            if n:
                referenced.add(needle)
            if needle in out:                 # target referenced without a placeholder label
                referenced.add(needle)
                out = out.replace(needle, repl)
        if out != txt:
            open(md, "w", encoding="utf-8").write(out)

    orphan = [new for needle, _, new in targets if needle not in referenced]
    if orphan:
        sys.stderr.write(f"WARNING: {len(orphan)} attachment(s) were restored on disk but have "
                         f"no link in any note: {', '.join(orphan[:10])}\n")

print(f"Restored {total} attachment filename(s).")
if placeholders_seen and not total:
    sys.stderr.write(
        f"WARNING: found {placeholders_seen} Yarle placeholder(s) (unknown_filename.*) "
        "but matched NONE to the ENEX by content hash. Attachment names were NOT "
        "restored — Yarle's output format or the ENEX may have changed. Investigate "
        "before importing to Notion.\n")
