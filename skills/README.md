# Skills

This folder contains all reusable agent skills for coding assistants (OpenCode, Claude Code, Codex, Cursor, and 75+ more).

Each skill lives in its own subfolder with a `SKILL.md` manifest and bundled, agent-agnostic scripts — deterministic by design, installable via [`npx skills`](https://www.npmjs.com/package/skills).

## Skills in this folder

| Skill | Description |
|-------|-------------|
| `cv-editor` | Tailor a resume to a job description — mirror JD keywords, keep every fact true, preserve the original DOCX formatting, and score with a deterministic ATS match (baseline → final). |

## Installing

Install the `cv-editor` skill to your current project:

```
npx skills add . --skill cv-editor -g
```

Install globally (available across projects):

```
npx skills add . --skill cv-editor -g -y
```

Restore all skills from a lock file:

```
npx skills install
```

## Requirements

* Node.js 22.20+ (for the `skills` CLI)
* Python 3.11+ and `python-docx` (for `cv-editor` scripts)

## Adding a new skill

1. Create a new folder under `skills/`, named after your skill (e.g. `skills/my-skill/`).
2. Add a `SKILL.md` manifest with `name` and `description` frontmatter.
3. Add deterministic helper scripts under `skills/<skill-name>/scripts/`.
4. Test the install: `npx skills add . --skill my-skill -g -y`

## License

MIT
