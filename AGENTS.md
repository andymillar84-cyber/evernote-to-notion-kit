# AGENTS.md — Evernote → Notion extraction runbook

**You are an AI coding agent (Claude Code) on the user's Mac.** The user wants to move their Evernote "second brain" out of Evernote and into Notion. Follow these steps **in order**, in plain language — the user is non-technical. **You hold the tools; the user makes the decisions.** Do the local extraction (Steps 1–4) yourself, but the steps marked 🚦 **GATE** are hard stops: show your work and wait for an explicit go-ahead — especially before writing anything into Notion.

Built and tested end-to-end on 2026-06-22. The gotchas below are real — don't skip them, and don't improvise around the provided scripts.

**Reassure the user up front:** this process is **read-only to Evernote** — it *copies* their notes out and never deletes or modifies anything in their Evernote account. The only things any script removes are local scratch folders on the Mac (the intermediate export/markdown, so re-runs start clean).

## Working principle — you hold the tools, the human directs

The **extraction half (Steps 1–4)** is local, read-only, and re-runnable — just do it. The **Notion half (Step 6)** writes into the user's *real* workspace, **is not reversible or idempotent** (a re-run makes duplicate pages), and needs judgement Evernote can't supply (which bucket a note belongs in). So:

- Treat 🚦 **GATEs** as hard stops. Present what you're about to do, get an explicit "yes," then act.
- Write into Notion **incrementally** — a small **pilot batch first**, the user checks it, *then* the rest. Never bulk-write on autopilot; that's where one mistake becomes a 400-page cleanup.
- When a decision is the user's (scope, structure, which bucket), **ask — don't guess.**

## Pipeline

```
Evernote → evernote-backup (CLI) → ENEX files → Yarle → Markdown → Notion
```

## Prerequisites — check first

Run and report these; if any are missing, ask the user before installing, then `brew install` them:
- `python3 --version`  (need 3.9+)
- `node --version` && `npx --version`  (need Node 18+)
- This kit assumes **macOS** (it uses `script` and `open`).
- If Homebrew is missing: point the user to https://brew.sh.

## Step 1 — Install the extractor  →  `bash scripts/1-setup.sh`

Installs the `evernote-backup` CLI into an isolated Python venv and writes a cert-safe wrapper at `~/.local/bin/eb`.
Two macOS gotchas are baked into the script (leave them in):
- `pip install --isolated` + `PIP_USER=0` — some Macs force pip into `--user`, which fails inside a venv.
- `certifi` + an `SSL_CERT_FILE` wrapper — the python.org Python otherwise dies on HTTPS with `CERTIFICATE_VERIFY_FAILED`.

Success = it prints `evernote-backup, version …`.

## Step 2 — Log in to Evernote  →  `bash scripts/2-login.sh`  *(the one interactive step)*

**Run this script in the BACKGROUND.** It opens the user's browser to Evernote; they sign in and click **Authorize**. No API key needed.

**Critical gotcha:** evernote-backup's OAuth aborts with *"OAuth requires user input!"* if it isn't attached to a terminal — which is exactly the case when you (an agent) launch it. The script wraps it in a pseudo-terminal (`script -q …`) so it works. **Do not run `eb init-db` directly — always use this script.**

What you do:
1. Launch `scripts/2-login.sh` in the background.
2. Tell the user: *"Your browser is opening — sign in to Evernote and click Authorize."*
3. Watch `~/evernote-export/login.log` for **`Successfully authenticated`**, or wait until `~/evernote-export/en_backup.db` exists. That means it's done.

The token lasts ~1 year, so this is a one-time step.

## Step 3 — Sync + export  →  `bash scripts/3-extract.sh`  🚦 GATE (scope)

Downloads all notes locally (the `sync` is **resumable** — if interrupted, just re-run), then exports to ENEX files in `~/evernote-export/enex/`.

🚦 **Agree the scope before exporting.** First run **list-only** — it syncs and prints the notebooks *without* exporting:
```
bash scripts/3-extract.sh --list-only
```
**STOP. Show the user the notebook list and ask which to migrate.** Then export scoped to their answer (notebook names after the work dir — no need to edit the script):
```
bash scripts/3-extract.sh ~/evernote-export "Projects" "Resources"
```
Export the whole account (`bash scripts/3-extract.sh` with no notebook names) only if the user explicitly says "everything."

## Step 4 — Convert to Markdown  →  `bash scripts/4-convert.sh`

Runs Yarle (**pinned** to a known-good version so an upstream release can't silently change the output format the post-processors depend on) to turn the ENEX into Markdown in `~/evernote-export/markdown/` — one file per note, foldered by notebook, attachments in `_resources/`. Uses `StandardMD` (Notion-friendly) and **omits `templateFile`** (a missing template path otherwise crashes Yarle). It then auto-runs two post-processors:
- `fix_attachment_names.py` — **restores the real attachment filenames** (Yarle writes them as `unknown_filename.N`; the fix matches each file back to the source ENEX by content hash, renames it, and fixes both the link target and label). Scoped per-notebook so notes that share a title across notebooks can't cross-link. If it ever finds placeholders but matches none, it prints a loud WARNING — stop and investigate before importing.
- `clean_markdown.py` — tidies Yarle's cosmetic quirks: moves the note's created/updated metadata out of an indented code-block into a clean quote under the title, and puts each attachment link on its own line.

## Step 5 — Review the conversion with the user  🚦 GATE (quality)

🚦 **STOP and review before touching Notion.** Open `~/evernote-export/markdown/`, report the note/notebook counts, and spot-check a few notes together — including one with an attachment and (if there is one) a web clip. **Get an explicit "looks good" before continuing to Step 6.** Be honest about what is proven vs. assumed — don't overstate fidelity.

**Verified** (39-note multi-notebook "nasty" corpus + 26 unit tests + a live Notion dress-rehearsal):
- ✅ Note **titles** — incl. parentheses, colons, slashes, emoji, and unicode — plus **body text** and **notebook folders**.
- ✅ The **"1.1.1" numbering tree** (rebuilt as nested pages in Notion at Step 6).
- ✅ **Tags** and **created/updated dates** — carried from the authoritative ENEX into the manifest/properties.
- ✅ **Rich text**: bold/italic, headings, bullet + numbered lists, **tables** (header row may render blank), blockquotes, and **Evernote code blocks** (survive as fenced ``` blocks, though indentation can be lost — note that plain `<pre>`/pasted-HTML "code" flattens to text).
- ✅ **Web clips**: body **and source URL** preserved (the URL is carried in the manifest's `source_url` and on Procedure A's metadata line).
- ✅ **Attachments + real filenames** across 19+ types incl. unicode, duplicates, spaces, and **images** (multiple per note). **Multi-notebook** exports and **duplicate titles across notebooks** are handled.

**Known limitations — state them plainly, don't paper over:**
- ⚠️ **Note-to-note internal links** survive only as a *titled link* (`[Other note](Other note)`): the text is kept, but it won't click through in Notion — re-link by hand if it matters.
- ⚠️ **Nested-tag hierarchy** flattens to leaf tag names (ENEX doesn't carry the hierarchy).
- ⚠️ Two attachments with **identical content but different names** collapse to the first name (rare).
- ⚠️ The **`number`** is a heuristic from the title — a title that *starts* with a version/measurement (e.g. `3.5 inch lens`, `2.0 Release`) may get a spurious number. Sanity-check before relying on it for nesting.
- ⚠️ iPhone **`.heic`** photos usually arrive as **`.jpg`** (Evernote converts on attach) — not verified here.
- ⚠️ Evernote **reminders** don't survive the ENEX format.

## Step 6 — Import into Notion

### 6a — Build the manifest + a plan to show the user  →  `python3 scripts/parse_for_notion.py --plan`

Writes `~/evernote-export/notion_import_manifest.json` — one record per note with the clean body **plus** structured metadata from the authoritative ENEX: `notebook`, the `"1.1.1"` `number` (+ `parent_number`), `tags`, `created`/`updated`, and any web-clip `source_url`. With `--plan` it also **prints the proposed note tree** (by notebook + number). Read the summary line **and the plan** back to the user. If it reports **`ENEX-unmatched: N`**, those N notes still import fine but with **blank tags/dates** (title+notebook didn't match an ENEX note — usually a Yarle-munged title or a duplicate-title overflow); safe to proceed.

### 6b — Agree the structure + bucket mapping  🚦 GATE (the important one)

The target depends on the user's Notion. Many "Second Brain"/PARA templates have **areas (buckets) → projects → tasks but no Resources/Notes database** — in that case the simplest faithful home is **child pages nested inside the relevant bucket** (Procedure A, recommended + verified). Power users can graduate to a **Resources database** (Procedure B).

🚦 **STOP and get two things from the user before ANY write:**
1. **The structure** — Procedure A (nested pages under a bucket) or B (a database)?
2. **The bucket mapping** — *which bucket does each notebook go under?* This is the one decision **you cannot derive** from Evernote (its notebooks aren't the user's buckets), so **ask explicitly** — e.g. "Your 'Resources' notebook — which bucket should these sit under?" Don't guess, and don't dump everything under one bucket unless told to.

Only proceed once the user has confirmed both.

### 6c — Procedure A: write in checkpointed batches  🚦 GATE (pilot first)

Recreates the "1.1.1" hierarchy as **nested pages** — the crown jewel, visually intact.

1. For the bucket the user named, get its `page_id` (or create it if they ask).
2. Order the manifest so parents precede children (by `number`); un-numbered notes go directly under the bucket.
3. Build each page: `create-pages` with **parent** = the `page_id` of the note whose `number` == this record's `parent_number` **within the same notebook** (else the bucket `page_id`). A single `create-pages` call supports only **one shared parent**, so build **level by level**, capturing each returned `page_id` before the next level. Page `content` = a metadata quote from the manifest — `> 📅 Created {created} · Updated {updated} · 🏷 {tags} · 📁 {notebook}` (append ` · 🔗 {source_url}` when present) — then the record's `body`. **Attachments:** the connector can't upload local files; if `attachments` is non-empty add a `📎 Attachment(s): …` line (files live in `~/evernote-export/markdown/**/_resources/`; use the built-in import below to bring them in).
4. 🚦 **PILOT, then checkpoint.** Write just the **first notebook (or first ~10 notes / one sub-tree)**, then STOP: `fetch` the bucket page + a deep node, show the user, and ask them to open Notion and confirm it looks right. **Only continue once they approve** — then write the rest in batches (≤100 pages/call; expect throttling).
5. Because the Notion write is **not idempotent**, if you stop and resume don't blindly re-run — skip notes already created (match by title/number) or start from a fresh bucket, so you don't duplicate.

(Trade-off: metadata lives in the page body, not as filterable properties — fine for an initial migration. Procedure B fixes that.)

### Large accounts, rate limits & resuming

- A real second brain can be hundreds of notes. The connector caps `create-pages` at **100 pages per call** and the Notion API throttles (~a few requests/sec) — **write in batches**, expect the odd retry, and don't submit everything at once.
- **The Notion write is NOT idempotent.** If a run is interrupted partway, re-running **creates duplicate pages**. To resume safely: either start from a fresh empty bucket, or check which `number`s/titles already exist and skip them. (Steps 1–3 are re-runnable — `eb sync` resumes; `4-convert.sh` rebuilds the Markdown from scratch each time.)

### 6d — Procedure B (optional upgrade): a Resources database

The **6b structure/bucket gate and the 6c pilot-then-checkpoint gate apply here too** — agree the schema with the user, then write a pilot batch and let them confirm before the full run. When the user wants notes filterable/sortable by tag, date, or number:

1. **Create the database** (distinct `notebook`s → Notebook options; distinct `tags` → Tags options):
   ```
   CREATE TABLE ("Name" TITLE, "Notebook" SELECT(...), "Number" RICH_TEXT,
                 "Tags" MULTI_SELECT(...), "Created" DATE, "Updated" DATE)
   ```
   To wire it into the template, add relations to the Buckets and Projects data sources (`fetch` them for IDs). Keep the returned `data_source_id`.
2. **One page per record** under that `data_source_id` (`create-pages`, ≤100/call): `content`=`body`; `properties`= `"Name"`=title, `"Notebook"`=notebook, `"Number"`=number, `"Tags"`=tags, `"date:Created:start"`=created, `"date:Updated:start"`=updated. `fetch` the schema if unsure of a value format.
3. **(Optional) "1.1.1" parent links:** add a self-relation, then set each row's parent to the row whose `Number` == its `parent_number`.

### Built-in Markdown import (for attachments)

For attachment-heavy notes: Notion → Settings → **Import** → **Markdown & CSV** → pick `~/evernote-export/markdown/`. Notion builds a page-tree and **uploads the files**, but sets no structured properties — combine with the manifest if you want both.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `OAuth requires user input!` | You ran `eb init-db` without the PTY wrapper. Use `scripts/2-login.sh`. |
| `CERTIFICATE_VERIFY_FAILED` | Call the `eb` wrapper (it sets the CA bundle), not the raw venv binary. |
| pip `--user` error inside the venv | Re-run `scripts/1-setup.sh` — it uses `--isolated` to fix this. |
| Yarle crash mentioning `sampleTemplate.tmpl` | Your Yarle config must **omit** `templateFile`. Use `scripts/4-convert.sh`. |
| Re-running login | The script detects an existing login and skips it (the token lasts ~1 year). To force a fresh login, delete `~/evernote-export/en_backup.db`, then re-run Step 2. |
| Login never finishes / port 10500 in use | A previous OAuth attempt is still holding the callback port. Stop it (`lsof -i :10500`, then `kill <pid>`) and re-run Step 2. |
| `Restored 0` + a WARNING about placeholders | Yarle's output or the ENEX changed and the filename match failed. Don't import — check the pinned Yarle version and the ENEX before proceeding. |
