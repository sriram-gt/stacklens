# Privacy

StackLens stores repository paths, indexed source, parsed facts, snapshots of graph entities, diagnostics and job history on local disk. SQLite is unencrypted. The default directory is ~/.stacklens. Set STACKLENS_HOME to a private, local directory outside any repository. Keep it out of synced folders. Managed clones and archives can contain additional files. Removal clears current SQL records and managed copies. Database free pages, logs and backups may retain remnants. Removal does not promise secure erasure.

Core analysis runs offline after setup. Public Git imports contact the selected host. Dependency installation and audits contact public package services. No repository telemetry is configured. Browser code, fonts and the editor are served locally.

## Optional providers

AI starts disabled. Set STACKLENS_PROVIDER to ollama, openai or groq and STACKLENS_MODEL to an available model. For external providers additionally supply STACKLENS_API_KEY in the server environment. Restart the server after changes. The application never reads a repository .env file for configuration. The API key is excluded from browser configuration and the parser environment.

Ollama uses 127.0.0.1 port 11434. Choose a locally executed model and check your daemon's cloud settings. OpenAI and Groq use their fixed HTTPS chat-completion endpoints. Custom hosts are unavailable. STACKLENS_CONTEXT sets a character budget from 500 to 12000. STACKLENS_AI_TIMEOUT controls the provider request timeout from 1 to 120 seconds. Invalid numeric values fall back to the documented defaults (3500 characters and 40 seconds).

Ask StackLens retrieves local matches and graph neighbors, selects short line ranges, redacts common secret patterns and shows the resulting snippets. Review your question, filenames and snippets before approving. Approval sends these data and an instruction to the selected provider. A changed preview needs new consent. A disconnected client prevents a new provider request when detected before sending, or cancels and waits for cleanup of an in-flight request. It cannot retract data already transmitted. Malformed claim envelopes fail with a generic error; individual claims with invalid references are omitted. Citations verify that a referenced snippet exists. They do not prove the answer follows from it.
