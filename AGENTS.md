# StackLens contributor instructions

Read docs/IMPLEMENTATION_STATUS.md and docs/DECISIONS.md before changing behavior. Work from the repository root. Use the existing Python package, shared snapshot queries and strict TypeScript frontend.

- Treat targets as untrusted. Never import, execute, build, install or mutate an analyzed target. Use deterministic evidence and preserve uncertainty.
- Maintain the parser process boundary, path restrictions, token checks, consent checks and transactional publication.
- Add semantic fixtures and negative cases. Bump the analyzer version when cached facts change. Add an Alembic revision for schema changes.
- Keep generated dependencies, local indexes, access tokens and external source out of Git. Do not publish, push or create releases without explicit authorization.
- Follow docs/development.md for Windows setup and checks. Run scripts/test.ps1 with -Browser after UI changes. Use the example only for screenshots.
- Update capability matrices and the implementation tracker with actual commands, results, limitations and the next task. Never claim verification you have not performed.
