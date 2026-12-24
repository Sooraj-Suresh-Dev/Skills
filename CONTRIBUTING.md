# Contributing

Thanks for wanting to contribute to this skills repo!

## How to add a new skill

1. Create a new folder under the repo root, named after your skill (e.g. `my-skill/`).
2. Add a `SKILL.md` manifest in that folder with `name` and `description` frontmatter:
   ```markdown
   ---
   name: my-skill
   description: One-line description of what the skill does.
   ---
   ```
3. Add any deterministic helper scripts under `<skill-name>/scripts/`.
4. Document how to run the skill in `SKILL.md` under a "How to run" section.
5. Add hard rules (agent-agnostic, no invention, formatting preservation, etc.).
6. Test the install:
   ```bash
   npx skills add . --skill my-skill -g -y
   ```
7. Open a pull request.

## Guidelines

- Skills must be **agent-agnostic**: standard `SKILL.md` + bundled scripts only. No Claude-Code-only tools, subagents, or slash-command internals.
- Scripts must be **deterministic**: same inputs always produce the same output, never LLM judgment.
- Never overwrite original files; write to `tailored_<originalname>` or similar.
- Fail loudly on errors (unknown IDs, stale hashes, missing dependencies).

## License

MIT
