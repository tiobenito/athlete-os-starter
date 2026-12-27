# Vault

This is your coach's memory. It's plain markdown files, nothing more — no database, no app that has to be running, no account. Your coach reads and writes these files directly every time it plans a session or reviews your week.

## Obsidian is optional

You do not need Obsidian, or any app, for this to work. Claude reads and writes the files directly. Obsidian (or any markdown editor) is just a nice way for *you* to browse and read your own training history if you want to — nothing here depends on it being open, or even installed. If you've never heard of Obsidian, ignore it and this all still works.

Setup creates `insights.md` empty in your vault (it is not shipped in the repo, it is generated the first time you set up the kit). The coach skill requires it to exist before its first planning cycle.

## Folder structure

```
vault/
├── athlete-profile.md      ← you, filled in from coach/athlete-profile.template.md
├── insights.md             ← accumulated learnings about how you respond to training
├── training-log/           ← one note per session
│   └── README.md           ← the note template + a filled example
└── races/                  ← one file per race on your calendar
    └── README.md           ← the race template
```

## Linking convention

Notes reference each other with `[[note-name]]` — the same double-bracket convention Obsidian (and most markdown-native tools) use. For example, a training-log note might link back to `[[Coastal Half]]` if that session was part of building toward that race, or a race file might link to key long-run notes with `[[2026-09-14-long-run]]`. This is optional but makes your own history easier to trace, and Claude will use it when writing notes so the vault stays navigable.

## What the coach writes after each session

Every time a session is prescribed, the coach writes a note into `training-log/` (see that folder's README for the exact template) with the prescribed session and rationale, and a spot for how it actually went. After the weekly review, or whenever a real pattern shows up, the coach adds a dated entry to `insights.md`.

## Keeping it from growing unmanageable

A markdown file per session for a year of training is a lot of files, but each one is tiny and Claude only reads the recent ones when planning (see `coach/SKILL.md`'s data protocol — last 7-10 entries plus `insights.md`). A few things keep it usable long-term:

- **`insights.md` is where the durable stuff lives.** Individual session notes are detail; patterns worth remembering long after the session itself is forgotten belong in `insights.md`, not buried across fifty daily notes.
- **Old training-log notes don't need to be deleted.** They're cheap (small text files) and Claude doesn't read the whole history every time — just the recent window plus whatever it's told to look up for a specific question ("how did my last taper go").
- **If it ever does feel unwieldy,** ask Claude to archive a season into a single summary note and move the individual files into a dated subfolder — the same way you'd archive old email. Nothing here forces you to do this on a schedule; it's your file system, do it when it bothers you and not before.
