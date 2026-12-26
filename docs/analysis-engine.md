# Analysis engine

## Indexing

Registration stores an absolute local path or a managed import. Discovery checks path components and excludes links, junctions, multiple hard links, private names, generated directories and nested ignore matches. Within each directory StackLens reads .gitignore then .stacklensignore. Deeper matching rules override earlier ones. Ignored directories are pruned. Templates such as .env.example are indexed as text. An ignore file at least 64 KiB is skipped. Keep sensitive data outside an approved tree.

Statuses distinguish analyzed languages, indexed configuration or text, unsupported files, binary content, oversized content, encoding failures and extraction failures. Ignored and protected entries stay outside the published inventory. Sizes count bytes. UTF-8 and UTF-8 with BOM are supported. A syntax warning can coexist with an analyzed file.

Each run rediscovers the tree. For unchanged path, content SHA-256 and analyzer version, the engine reuses the previous successful facts. All bindings and edges are rebuilt. Deleted files disappear when the transaction publishes. A parser crash or timeout discards that worker. The next changed file starts a fresh process.

## Evidence and resolution

Tree-sitter scans Python, JavaScript, JSX, TypeScript, TSX and Java. Python's standard AST supplies scope and decorator details. JavaScript adapters walk named children, including arrow declarations and imports. Java uses explicit package and class names. A conservative line parser handles multiline Prisma models. JSON, TOML, YAML nodes and requirements files supply manifest evidence.

The resolver builds per-file qualified declaration maps, then binds imports, resolves simple names and computes literal router prefixes. A unique syntactic call match is inferred. Ambiguous and missing targets are retained as unresolved. SQLAlchemy and Prisma foreign keys link by unique declared name. NetworkX computes import degrees and strongly connected components. Impact follows reverse dependencies and expands file definitions. Depth counts edges. A highlighted path indicates a possible consequence.

Diagnostics compare the latest two published inventories. Change samples are capped at 200 per category. HEAD is recorded for loose references and detached hashes. Git index v2/v3 inspection compares raw UTF-8 working bytes against staged blobs, without running Git in the working directory. Missing or unsupported indexes yield null. Filters, line-ending normalization, sparse indexes, packed refs, submodules and linked worktrees can make comparisons incomplete. Reanalysis of a clone reads the local copy.

## Search and scale

SQLite escaped substring search is the authoritative portable predicate. For eligible literal content searches a local optional FTS5 trigram candidate index avoids scanning irrelevant files; see [content search](content-search.md). It ranks exact and prefix names above contained and path-only matches, returns one snippet per matching file, pages entity matches with stable ordering, and supports language and type filters. This preserves partial identifiers and punctuation. It can scan the entire bounded snapshot. The content index adds disk/publication cost; token-ranked entity search and full-text relevance are further work. See [measurements](benchmarks.md).
