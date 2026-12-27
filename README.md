# Skills

A collection of reusable agent skills for coding assistants (OpenCode, Claude Code, Codex, Cursor, and 75+ more). Each skill lives in its own folder with a `SKILL.md` manifest and bundled, agent-agnostic scripts — deterministic by design, installable via [`npx skills`](https://www.npmjs.com/package/skills).

## Skills in this repository

| Skill | Description |
|-------|-------------|
| `cv-editor` | Tailor a resume to a job description — mirror JD keywords, keep every fact true, preserve the original DOCX formatting, and score with a deterministic ATS match (baseline → final). |

## Installing

Install the `cv-editor` skill to your current project:

```
npx skills add Sooraj-Suresh-Dev/Skills --skill cv-editor
```

Install globally (available across projects):

```
npx skills add Sooraj-Suresh-Dev/Skills --skill cv-editor -g
```

Restore all skills from a lock file:

```
npx skills install
```

## cv-editor skill

Given a job description (JD) and a resume, `cv-editor` produces a tailored resume that:

* **Mirrors the JD's keywords** — rewords and reorders to reflect the role's terminology
* **Keeps every fact true** — never invents skills, tools, employers, titles, dates, or metrics
* **Preserves the original DOCX formatting** — edits only the text of existing paragraphs/runs; never overwrites the original
* **Reports a deterministic ATS match score** with a clear breakdown (baseline → final), not LLM judgment

See `skills/cv-editor/SKILL.md` for the full manifest (how to run, hard rules, file structure).

## Requirements

* Node.js 22.20+ (for the `skills` CLI)
* Python 3.11+ and `python-docx` (for `cv-editor` scripts)

## License

MIT
