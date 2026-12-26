# Architectural decisions

## Native first

Use a single installable src package with Typer and loopback FastAPI entry points. The web build is a local asset directory. SQLite WAL and SQLAlchemy Core provide transactional writes and an Alembic baseline. NetworkX handles graph algorithms. No external queue, database or model is needed.

## Snapshot consistency

Publish one repository's results in a single transaction. Reuse successful path, hash and version matches. Rebuild the cross-file graph on every run so deleted or renamed bindings disappear. Retain snapshot text to serve the exact analyzed lines. Source retrieval never joins request paths to disk. Keep at most 20 metadata summaries per registration in the same publication transaction; do not retain old source/graph data.

## Untrusted syntax

Parse in a separate isolated Python interpreter with bounded JSON responses. Avoid pickle, target-provided plugins and execution of project code. Keep path checks, size limits and cancellation separate from semantic extraction. Preserve unresolved references and distinguish inferred calls. Use stable occurrence IDs scoped to a registration.

## Workstation privacy

Require a bearer token and explicit root approval. Use a fragment for the launch link to keep the token out of HTTP access logs. Provider destinations are fixed. Require a fresh evidence digest and explicit consent for a provider request. An answer can only cite snippets selected by the server.

## Tradeoffs

SQLite substring search supports partial names and punctuation with portable behavior. Optional contentless FTS5 trigram indexing narrows eligible content candidates; the literal filter remains authoritative and unsupported builds or disabled indexes fall back to scans. NetworkX and bounded views keep the architecture simple but require loading an entire graph server-side. Git change inspection reads loose references and selected index formats directly, avoiding Git commands that might consult untrusted local configuration. Prefer narrow tested semantics over speculative framework detection.
