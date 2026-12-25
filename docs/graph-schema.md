# Graph schema

The entities table is keyed by repository and identifier. Indexed columns hold kind, name and path. The JSON payload adds line, end, analyzer, version, status and meta. Edge rows also carry source and target IDs. Source ranges are one-based and inclusive. Paths use forward slashes. File nodes refer to the whole snapshot file. Package records without precise token coordinates link to the manifest beginning.

IDs derive from repository ID, path, type, qualified or display name and occurrence number. Edges use endpoints, kind and occurrence. IDs survive unrelated line edits. Renames, reordered duplicate declarations, removal and re-registration can change IDs.

| Evidence | Meaning |
| --- | --- |
| confirmed | Observed declaration, literal route composition or direct match under the resolver's rules |
| inferred | Static candidate such as a matching function call or Python public export |
| unresolved | Unknown dispatch, missing import target or incomplete route prefix |

Files DEFINE symbols, services, endpoints and models via DEFINES. IMPORTS and EXPORTS describe module boundaries. CALLS, REFERENCES, INHERITS and IMPLEMENTS describe symbol relations. DEPENDS_ON points to dependency declarations or lockfile observations. ROUTES_TO connects handlers. MAPS_TO_TABLE and HAS_FOREIGN_KEY describe model structure. Modules aggregate file paths on request. Reachability excludes no uncertainty automatically. Consumers should inspect status.

Markdown and Mermaid exports escape or restrict repository strings. JSON and GraphML retain detailed evidence. Browser SVG represents the current bounded layout. Review exports before sharing them.
