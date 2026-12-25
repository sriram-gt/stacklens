# Architecture

StackLens runs as one local application. Both command surfaces use the same snapshot format, parser and resolver.

```mermaid
flowchart LR
  CLI[Typer CLI] --> Jobs
  Browser[React workspace] --> API[FastAPI]
  API --> Jobs[Job coordinator]
  Jobs --> Ingest[Discovery and hashing]
  Ingest --> Parser[Isolated Python worker]
  Parser --> Facts[Per-file facts]
  Facts --> Graph[Resolver and NetworkX]
  Graph --> SQLite[(SQLite WAL)]
  SQLite --> Ingest
  SQLite --> Queries[Snapshot queries and reports]
  Queries --> CLI
  Queries --> API
  Queries --> Preview[Evidence preview]
  Preview -->|explicit consent| Provider[Optional provider]
```

## Write path

The CLI runs one job synchronously. FastAPI schedules up to two background threads and checks the persisted queue before admitting more work. A repository file lock spans queueing through publication. A worker is started lazily on the first changed file. Isolated Python mode loads the installed StackLens package and exchanges bounded JSON over pipes. The worker runs trusted adapters only. No repository import paths are added.

SQLAlchemy Core opens a per-workspace database. Alembic upgrades it at startup under a schema lock. The initial migration creates the baseline tables. The coordinator writes jobs independently of the snapshot transaction. A failure before commit leaves the old graph available. On startup the server marks unfinished jobs interrupted unless another process holds the lock.

## Read path

Repository lists, source snapshots, manifests, findings, searches and exports read SQLite. The graph service loads one repository graph server-side, constructs a bounded view and returns only matching nodes and edges. The client uses React Flow and Dagre for layout. Monaco and the overview chart load on demand. TanStack Query refreshes the current job and invalidates cached views after publication. Zustand keeps the current page, selection and graph focus.

## Boundaries

The CLI and web service share the configured home. Operator registration grants the authenticated local workspace access to an index and allows reanalysis. This is a single-user trust boundary. The product does not provide tenant isolation, a remote account system or hardened public hosting.
