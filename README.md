# skills — home repo

This is the home repo for my skills. Each skill lives in its own folder under this repo:

| Skill | Folder | Description |
|-------|--------|-------------|
| cv-editor | `cv-editor-skill/` | Tailor a resume to a job description with a deterministic ATS score |

## Adding a new skill

1. Create a branch from `main`: `git checkout -b skill/<name>`
2. Add the skill folder with at least `SKILL.md` and `README.md`
3. Update this root `README.md` table with the new skill row
4. Commit on the branch, then squash-merge into `main`

## Convention

Every skill folder must contain:

- `SKILL.md` — skill manifest (short, imperative)
- `README.md` — skill documentation and usage

See `CONTRIBUTING.md` for details.
