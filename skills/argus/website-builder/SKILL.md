---
name: argus-website-builder
description: "Build, edit, check, preview, version and hand off websites for Kyle's local-business clients."
version: 1.0.0
author: Kyle Wilson
license: MIT
platforms: [linux, macos, windows]
required_environment_variables:
  - name: ARGUS_PYTHON
    prompt: Path to ARGUS's Python (set by ARGUS-2.0/setup/install.ps1)
    help: Run setup/install.ps1 from the ARGUS-2.0 repo.
  - name: ARGUS_HOME
    prompt: ARGUS data folder
    optional: true
metadata:
  hermes:
    tags: [ARGUS, Websites, Web Design, Clients, HTML]
    related_skills: [argus-outbox]
---

# ARGUS Website Builder

Kyle sells websites to local businesses (home services first: plumbers,
HVAC, electricians, landscapers, cleaners). Sites should look custom,
load fast on phones, and contain only real business information.

## Build a new site

1. **Research the business** with web search: name, services, service area,
   phone, address, hours, reviews, license/insurance claims, existing site
   and social pages. Never invent facts. If something is unknown, leave it
   out and list it for Kyle at the end.
2. **Propose a direction in 4-6 lines** (layout, colors, sections, the one
   thing that makes this business stand out) and ask Kyle to confirm before
   building, unless he said to just build it.
3. **Create the folder:** `"$ARGUS_PYTHON" -m argus_lib.sites new <slug>` (slug like `joes-plumbing`).
4. **Write `index.html`** into the printed folder with your file tools:
   - One self-contained HTML file is preferred (inline CSS/JS). Extra pages
     (`about.html`) or an `assets/` folder are fine.
   - Required: `<title>`, `<meta name="viewport" ...>`, `<meta name="description" ...>`,
     alt text on every image, `tel:` links on phone numbers, a clear call to action
     above the fold.
   - Only use images you found for this business or properly licensed stock
     URLs over https. No placeholders.
5. **Check it:** `"$ARGUS_PYTHON" -m argus_lib.sites check <slug>` and fix every ERROR and
   as many WARNINGs as possible.
6. **Show Kyle:** `"$ARGUS_PYTHON" -m argus_lib.sites preview <slug>` opens it in his browser.

## Edit an existing site

Always snapshot first so the change can be undone:

```bash
"$ARGUS_PYTHON" -m argus_lib.sites snapshot <slug>
# ...edit files...
"$ARGUS_PYTHON" -m argus_lib.sites check <slug>
```

Undo: `"$ARGUS_PYTHON" -m argus_lib.sites versions <slug>` then
`"$ARGUS_PYTHON" -m argus_lib.sites revert <slug> [version]`.

## Hand off or publish

- Zip for a client: `"$ARGUS_PYTHON" -m argus_lib.sites export <slug>`
- Put it on the public internet: load the **argus-outbox** skill and queue
  `publish <slug>`. You cannot publish directly.
- All sites: `"$ARGUS_PYTHON" -m argus_lib.sites list`

## Finish with

The folder path, what you couldn't verify (missing hours, unconfirmed
license, etc.), and the next step (preview, revise, or queue publish).
