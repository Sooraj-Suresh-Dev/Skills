# Contributing skills

Each skill is its own folder under this home repo.

## Folder convention

```
<skill-name>/
├── SKILL.md        # skill manifest (required)
├── README.md       # skill documentation (required)
└── scripts/        # bundled helper scripts (optional)
```

- `SKILL.md` must be short and imperative — what the skill does, how to run it, hard rules.
- `README.md` documents installation, usage, and file structure.
- Never commit generated runtime outputs (e.g. `tailored_*.docx`, `edits.json`, `__pycache__/`). These are covered by the root `.gitignore`.

## Branch & merge

- Branch from `main`: `git checkout -b skill/<name>`
- Commit your work on the branch
- Squash-merge into `main`: `git merge --squash skill/<name>`, then commit

This keeps `main` clean: one commit per skill.
