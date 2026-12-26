# Privacy

StackLens stores repository paths, indexed source, parsed facts, snapshots of graph entities, diagnostics and job history on local disk. SQLite is unencrypted. The default directory is ~/.stacklens. Set STACKLENS_HOME to a private, local directory outside any repository. Keep it out of synced folders. Managed clones and archives can contain additional files. Removal clears current SQL records and managed copies. Database free pages, logs and backups may retain remnants. Removal does not promise secure erasure.

Core analysis runs offline after setup. Public Git imports contact the selected host. Dependency installation and audits contact public package services. No repository telemetry is configured. Browser code, fonts and the editor are served locally.

## Optional providers

AI starts disabled. Set STACKLENS_PROVIDER to ollama, openai or groq and STACKLENS_MODEL to an available model. For external providers additionally supply STACKLENS_API_KEY in the server environment. Restart the server after changes. The application never reads a repository .env file for configuration. The API key is excluded from browser configuration and the parser environment.

Ollama uses 127.0.0.1 port 11434. Choose a locally executed model and check your daemon's cloud settings. OpenAI and Groq use their fixed HTTPS chat-completion endpoints. Custom hosts are unavailable. STACKLENS_CONTEXT sets a character budget from 500 to 12000. STACKLENS_AI_TIMEOUT controls the provider request timeout from 1 to 120 seconds. Invalid numeric values fall back to the documented defaults (3500 characters and 40 seconds).

Ask StackLens retrieves local matches and graph neighbors, selects short line ranges, redacts common secret patterns and shows the resulting snippets. Review your question, filenames and snippets before approving. Approval sends these data and an instruction to the selected provider. A changed preview needs new consent. A disconnected client prevents a new provider request when detected before sending, or cancels and waits for cleanup of an in-flight request. It cannot retract data already transmitted. Malformed claim envelopes fail with a generic error; individual claims with invalid references are omitted. Citations verify that a referenced snippet exists. They do not prove the answer follows from it.

### Checking an installed Ollama model

Selecting Ollama does not contact it. After you approve an exact preview, StackLens first queries
the loopback daemon's `GET /api/tags`. It sends no question, snippets or API key in that check.
The configured name must match a single installed model with a positive size; an omitted tag
means `:latest`. A cloud tag, an alias reported with a remote model or host, an unavailable
daemon, or an unrecognized inventory blocks the chat request. StackLens never pulls a model.
This is a check of the daemon's own metadata, not independent proof of where inference runs.

To validate actual inference with public sample data:

1. Use a trusted local Ollama daemon, [disable its cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollama-cloud-features)
   and confirm the chosen local model is already present in `ollama list`. Do not select a cloud alias.
2. Set `STACKLENS_PROVIDER=ollama` and `STACKLENS_MODEL` to that exact name, then restart StackLens.
3. Load the bundled Harbor example, open **Ask StackLens** and ask about a named symbol (for
   example, `get_order`). Inspect the displayed question, destination and excerpt list before
   approving. Stop if any evidence is unexpected. No external provider key is needed.
4. Check that the response cites a displayed excerpt and that opening it shows the expected
   source lines. A valid empty answer means the model returned no usable cited claims; it does
   not demonstrate a useful answer. Record the exact model tag and versions when reporting a run.

`tests/test_ollama_contract.py` checks consent, the reviewed payload and cited response over a real
loopback HTTP connection to a fixture. It does **not** run a model or measure answer quality.
