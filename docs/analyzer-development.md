# Add an analyzer

1. Add an extension and language in ingest.py. Pin a compatible grammar in pyproject.toml and refresh uv.lock.
2. Verify node names against the installed grammar. Register its language constructor in syntax.grammar. Register language-specific extraction in syntax.parse or a trusted adapter in plugins.adapters.
3. Each adapter receives the indexed file, a mutable facts dictionary, the optional Python AST and the optional Tree-sitter root. Output must be JSON serializable. Return declarations with name, q, kind, line, end and exported. Imports contain module, original name, local alias, source line and lexical scope. References contain scope, expression, edge type and line.
4. Keep intra-file facts cacheable. Resolve cross-file targets in graph.build. Preserve ambiguity. Add role evidence, route mounts or model columns only when the source supports them.
5. Increment VERSION for changed extraction semantics. Add malformed and ambiguous examples, line and graph assertions, cache invalidation checks, and update the README matrix.
6. Run the tests from the repository root as described in [development](development.md).

Never load an analyzer, macro, language server, application configuration module or executable from the target. Native parser code runs in a separate process. That process is still trusted local code.
