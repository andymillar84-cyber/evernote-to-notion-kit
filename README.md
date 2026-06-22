# Evernote → Notion extraction kit

A tested, **agent-driven** pipeline to move an Evernote "second brain" (notebooks of notes + attachments) into Notion. Built for **macOS**.

You don't run commands yourself — your AI assistant does.

**Safe & non-destructive.** This only ever *reads* from Evernote and *copies* your notes out — it never deletes or changes anything in your Evernote account. Your notes stay exactly where they are; the tool just makes a copy and turns it into Markdown for Notion. (The only thing it deletes is local scratch folders on your Mac, so re-runs start clean.)

## How to use

1. Open **Claude Code** (inside the Claude desktop app, or in a terminal).
2. Paste this repo's URL and say:
   > **"Clone this repo and follow AGENTS.md to migrate my Evernote into Notion."**
3. Claude checks prerequisites, installs the tools, **opens your browser once** so you can sign in to Evernote, then syncs and converts your notes to Markdown — **pausing to check with you** at the decisions that matter (which notebooks, how it should look, which bucket each one goes under).

**You stay in the loop.** You sign in to Evernote once, pick which notebooks to migrate, and approve the Notion layout. Claude does the mechanical work and **writes into Notion in small batches — you confirm a sample before it does the rest.** Nothing lands in your Notion without your go-ahead.

## What it produces

`~/evernote-export/markdown/` — one Markdown file per note, organised into folders by notebook, with attachments alongside. Claude then walks you through importing it into Notion.

## What's been tested

End-to-end on 2026-06-22 (python.org + Homebrew macOS): **install → browser login → sync → export → convert → manifest → live Notion import**, validated on a **39-note, 2-notebook "nasty" corpus** plus **27 unit tests**.

**Verified:** note titles (incl. parentheses, colons, slashes, emoji, unicode), body text, notebook structure, the **1.1.1 numbering tree** (rebuilt as nested Notion pages), **tags**, **created/updated dates**, **rich text** (bold/italic, headings, lists, tables, code, blockquotes), **web clips** (incl. source URL), and **attachments + real filenames** (19+ types incl. images, duplicates, spaces; multi-notebook).
**Known limitations:** note-to-note internal links survive as titled (non-clickable) links; nested-tag hierarchy flattens to leaf names; iPhone `.heic` usually arrives as `.jpg`; reminders don't survive ENEX. `AGENTS.md` (Step 5) has the full honest list.
