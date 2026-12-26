# Threat model

The user, installed runtime, trusted StackLens checkout and private workspace are trusted. Repositories, archive entries, repository text, other web origins and model responses are untrusted. The local token is the authority to inspect all registered repositories. Keep the printed URL private. The browser removes its fragment and stores the token in session storage. Close the tab and restart the process to rotate an automatically generated token.

## Controls

- Loopback binding, bearer authentication, restricted origins and hosts, no permissive CORS, request size checks and production CSP. Production assets run from the same origin.
- Operator-approved roots and CLI registration. Source retrieval uses exact indexed snapshot keys. Ignore rules, private-name filtering, link and reparse checks constrain discovery.
- ZIP entries are checked for Windows device names, path separators, traversal, special file modes, compression ratio, entry count and cumulative size. Extraction uses exclusive creation under a fresh root.
- Public Git import permits simple HTTPS URLs on GitHub, GitLab and Bitbucket. The importer checks a public address, passes a curl resolution mapping to Git, disables redirects, global/system configuration, prompts, hooks, submodules and other protocols, and checks elapsed time and disk use. Keep Git current. Clone progress reports bytes against the allowed budget.
- Parsing uses an isolated Python interpreter with a filtered environment, bounded JSON request/response frames and a per-file wall timeout. Cancellation is checked while waiting for parser I/O. On Linux the worker also sets hard caps on virtual address space (512 MiB), cumulative worker CPU time (300 seconds) and core dumps (disabled) before loading the parsers. Tighter inherited limits are preserved. No analyzed repository code, dependency installation, shell scripts, application endpoints or databases are invoked. Job publication is transactional.
- Untrusted Markdown is downloaded as text. The browser renders strings through React. SVG labels are escaped. Provider text cannot invoke tools. Review [privacy](privacy.md) before enabling a provider.

## Residual risks

This is a single-user developer tool. The parser subprocess has the user's OS permissions and is not a filesystem or network sandbox. Linux resource limits constrain the worker process, not the parent job or system-wide memory. Windows and macOS have the protocol and wall-time controls, not the Linux CPU or address-space caps. Concurrent replacement of filesystem entries can race checks. Do not scan an actively hostile writable share. A malicious archive central directory or Git transfer can consume resources between checks. Use an isolated account, filesystem quotas or an isolated environment for hostile inputs. A local process with the same user rights can read memory or index files. Filename and content filters are heuristic. Protect sensitive directories explicitly.

Use the native server for local work. The optional container binds internally on all interfaces and requires a token. Compose publishes only to loopback. Avoid sharing its network with untrusted containers. There is no public deployment mode or TLS termination.
