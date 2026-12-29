# Real-source checks for Phase 3

The opt-in corpus checks that StackLens points to the right file and line in three small slices of real projects. Routine tests do not need GitHub or the upstream sources. No target project is installed, imported, built or run.

| Slice | Revision and license | What the verifier checks |
| --- | --- | --- |
| Flask's tutorial application (Python) | [Flask 3.1.1](https://github.com/pallets/flask/tree/7fff56f5172c48b6f3aedf17ee14ef5c2533dfd1), [BSD-3-Clause](https://github.com/pallets/flask/blob/7fff56f5172c48b6f3aedf17ee14ef5c2533dfd1/LICENSE.txt) | The app factory at [line 6](https://github.com/pallets/flask/blob/7fff56f5172c48b6f3aedf17ee14ef5c2533dfd1/examples/tutorial/flaskr/__init__.py#L6), `get_db` at line 9, and the relative import in `auth.py:14` resolving to `db.py`. |
| Redux Toolkit's store configuration (TypeScript monorepo) | [`69820b1`](https://github.com/reduxjs/redux-toolkit/tree/69820b1eeba213891b8b32c113358c8b748801c6), [MIT](https://github.com/reduxjs/redux-toolkit/blob/69820b1eeba213891b8b32c113358c8b748801c6/LICENSE) | A confirmed function at [`configureStore.ts:121`](https://github.com/reduxjs/redux-toolkit/blob/69820b1eeba213891b8b32c113358c8b748801c6/packages/toolkit/src/configureStore.ts#L121) and its relative import at line 33 resolving to the sibling module. |
| JupyterLab core configuration (Python + TypeScript) | [v4.4.5](https://github.com/jupyterlab/jupyterlab/tree/71239d1fc061ed720ab4fe9ef800e45cbba8991e), [BSD-3-Clause](https://github.com/jupyterlab/jupyterlab/blob/71239d1fc061ed720ab4fe9ef800e45cbba8991e/LICENSE) | Python `CoreConfig` at line 42 and TypeScript `ActivityMonitor` at line 10. In the [barrel file](https://github.com/jupyterlab/jupyterlab/blob/71239d1fc061ed720ab4fe9ef800e45cbba8991e/packages/coreutils/src/index.ts#L8-L9), line 8 resolves to the indexed module; line 9 must stay unresolved because its module is intentionally absent from the slice. |

## Reproduce

From the StackLens checkout with the frozen Python environment installed:

```sh
# Fetch 16 files (including each project's license) into a NEW directory.
uv run --frozen python scripts/phase3_corpus.py --download ../stacklens-phase3-sources

# No network or upstream tooling is required for this step.
uv run --offline --frozen python scripts/phase3_corpus.py --verify ../stacklens-phase3-sources
```

The [verifier](../scripts/phase3_corpus.py) pins each source URL to a full Git commit and checks every file's SHA-256, both on download and before analysis. Keep this cache outside the StackLens checkout. To run elsewhere without network access, copy the cache unchanged, including the license files. Only the allowlisted, hash-verified files are copied into a temporary input tree; the temporary index does not touch your normal StackLens history.

Successful verification prints actual file/node/edge counts and the analyzer version. A missing or changed file, missing expected declaration/import, falsely resolved negative case, or mismatch between cold and unchanged incremental graph records fails the run. Counts are descriptive: a legitimate improvement may change them without changing the checked evidence.

## Scope

These are **source slices**, not analyses of three complete production installations. Omitted imports are expected. The Redux slice is from a monorepo, but its selected edge is a relative import, not proof of support for every workspace configuration. These gates do not measure overall precision/recall, establish latency or memory limits, or certify runtime behavior. Use the dedicated alias, workspace and change-parity tests for their respective edge cases.
