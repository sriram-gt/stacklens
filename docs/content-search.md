# How content search works

The **Content** search returns the first literal match in each matching file from
the selected repository's published snapshot. Ranking, language filters,
pagination, snippets and line numbers are the same with or without the index.
Wildcards, quotes and words such as `OR` are treated as text, not query syntax.

When the local SQLite build includes FTS5's trigram tokenizer, StackLens indexes
source text using sets of three-character substrings. For ASCII searches of
three or more characters, it looks up candidate files first, then checks the
ordinary literal comparison. Short or non-ASCII searches, and builds without
the tokenizer, use the original SQLite scan. Symbol and path search do not
use FTS. No provider, network service or extra package is involved.

The contentless index adds disk and publication cost, but stores no second
copy of the source or token offsets. Its first build reads existing snapshots;
edits, deletions and reanalysis update it alongside the source in the same
transaction. If a workspace is moved to a SQLite build without the tokenizer,
search and writes continue without FTS; when the tokenizer becomes available
again the index is rebuilt from current data.

To trade faster indexing and less disk use for slower searches, stop StackLens,
set `STACKLENS_FTS=0` in the launching shell, then restart. Use the same setting
for all processes sharing a workspace. Restoring the default enables rebuilding.
SQLite may reuse freed pages without shrinking the database file.
