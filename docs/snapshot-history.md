# Browsing analysis history

Each registration retains its 20 most recent successful or warning-bearing analyses,
including unchanged runs. The current source and graph are still replaced as one
transaction. Cancelling an analysis or failing to publish it does not add a history
entry or evict one. Entries are ordered by publication, not wall-clock time or Git
revision. Removing the registration removes its retained entries too.

In the local web app, open **Diagnostics → Retained snapshots** and select a
publication. **Analysis attempts** and current changes are shown separately.

Use `stacklens history PATH` to list snapshot IDs, then
`stacklens history PATH --snapshot ID --json` to inspect one. The authenticated
API also supports:

- `GET /api/v1/repos/{rid}/snapshots?offset=0&limit=20`: newest first; 1–20 per
  request. Returns IDs, Unix timestamps (seconds), Git revisions (null if unavailable),
  and counts of files, nodes and edges.
- `GET /api/v1/repos/{rid}/snapshots/{id}`: the same fields plus analyzer version,
  previous revision, reused file count, cycles, unresolved edges, and samples of
  added, modified, removed and Git-unstaged repository-relative paths. A group
  is null when unavailable; otherwise `paths` has at most 20 names and `partial`
  flags omitted entries, including names longer than 512 characters. Missing,
  evicted and wrong-repository snapshot IDs return 404.

History is **metadata**, not a source backup. Old source lines, symbol/edge data,
and warnings are not copied into it. File names and change paths may still disclose
project information; protect the private StackLens directory. The job list has a
different purpose: it records attempts, including failures and cancellations.
Upgrading an existing index seeds one entry per previously published current
summary, not one per old job. There is no arbitrary historical graph/source replay
or full historical diff.
