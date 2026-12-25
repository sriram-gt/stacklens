# Local API

Use the origin printed by the server without the fragment. Every API request needs an Authorization header with the Bearer scheme and the local token. Browser origins and Host values are checked. JSON mutations and raw ZIP uploads need a bounded Content-Length. Failures use an error field. OpenAPI is available at authenticated GET /api/v1/openapi.json. The application serves no remote documentation scripts.

All paths below start with /api/v1. R means /repos/{rid}.

| Method and path | Purpose |
| --- | --- |
| GET /health, /provider | Approved roots, limits, enabled provider and context budget |
| GET /repos, R | Registered workspaces and snapshot summaries |
| POST /repos | JSON with kind local, git or example and a location string for local or git. Returns repo and job identifiers |
| POST /zip | Raw ZIP bytes. Returns repo and job identifiers |
| DELETE R | Forget snapshot and remove only managed import data |
| GET or POST R/jobs | Last 50 jobs or new analysis. POST supports incremental and generated booleans |
| GET /jobs/{jid}, POST /jobs/{jid}/cancel | Poll status or request cooperative cancellation |
| GET R/tree, R/source | Immediate children by folder, or snapshot text and findings by exact path |
| GET R/search | q, kind, language, method, framework, content, limit and offset. Use kind endpoint or model for inventories |
| GET R/architecture, R/dependencies | Role-bearing files, import degrees and cycle groups |
| GET R/graph | mode files, modules, all, schema, apis or impact. Optional focus ID, q, kind, relation, depth 1–8, limit 1–100 and offset |
| GET R/export | format markdown, json, mermaid, graphml or openapi |
| POST R/preview | Question string in the question field. Returns reviewed evidence and a digest |
| POST R/ask | Same question, digest and consent true. Returns claims with validated source references |

Poll roughly once a second until completed, warnings, failed, cancelled or interrupted. An active job can coexist with an older published result. Check job ID before switching snapshots. The UI uses polling to resume after a lost connection. An interrupted job requires a new analysis.
