import { useState, lazy, Suspense, useRef } from "react";
import {
  Folder,
  FileCode,
  ChevronDown,
  Copy,
  ArrowLeft,
  Download,
  Search,
  ArrowUpRight,
  ShieldCheck,
} from "lucide-react";
import {
  useUI,
  useData,
  api,
  download,
  token,
  enc,
  type Repo,
  type Job,
  type Item,
  type Graph,
} from "./client";
import { Explorer, Inspector } from "./Graph";
import { History } from "./History";
const Code = lazy(() => import("./Code"));
type Props = { base: string; repo: Repo; jobs: Job[] };
function treeItem(path: string, line = 1): Item {
  return {
    id: "",
    kind: "text",
    name: path,
    path,
    line,
    end: line,
    status: "confirmed",
    meta: {},
  };
}
function Tree({
  base,
  folder = "",
  open,
}: {
  base: string;
  folder?: string;
  open: (i: Item) => void;
}) {
  const [expanded, toggle] = useState<string[]>([]),
    [offset, skip] = useState(0);
  const query = useData<
    { name: string; path: string; directory: boolean; status: string }[]
  >(base + "/tree?folder=" + enc(folder) + "&offset=" + offset);
  return (
    <div className="tree">
      {query.error?.message}
      {query.data?.map((n) => {
        const visible = expanded.includes(n.path);
        return (
          <div key={n.path}>
            <button
              title={n.path + " · " + n.status}
              onClick={() =>
                n.directory
                  ? toggle(
                      visible
                        ? expanded.filter((p) => p !== n.path)
                        : [...expanded, n.path],
                    )
                  : open(treeItem(n.path))
              }
            >
              {n.directory ? (
                visible ? (
                  <ChevronDown />
                ) : (
                  <Folder />
                )
              ) : (
                <FileCode />
              )}
              {n.name}
            </button>
            {visible && <Tree base={base} folder={n.path} open={open} />}
          </div>
        );
      })}
      <Pager
        offset={offset}
        skip={skip}
        count={query.data?.length}
        size={100}
      />
    </div>
  );
}
function Pager({
  offset,
  skip,
  count,
  size = 50,
}: {
  offset: number;
  skip: (v: number) => void;
  count?: number;
  size?: number;
}) {
  return (
    <div className="row">
      {offset > 0 && (
        <button onClick={() => skip(offset - size)}>Previous</button>
      )}
      {count === size && (
        <button onClick={() => skip(offset + size)}>Next</button>
      )}
    </div>
  );
}
function Source({ base }: Props) {
  const { selected, select, go } = useUI();
  const [back, push] = useState<Item[]>([]);
  const src = useData<{ text: string; findings: Item[] }>(
    base + "/source?path=" + enc(selected?.path || ""),
    !!selected,
  );
  function open(i: Item) {
    if (selected) push([...back, selected]);
    select(i);
  }
  return (
    <div className="workspace">
      <aside className="files">
        <h3>Files</h3>
        <Tree base={base} open={open} />
      </aside>
      <section className="canvas">
        {selected ? (
          <>
            <div className="tools">
              <button
                title="Back"
                disabled={!back.length}
                onClick={() => {
                  select(back.at(-1));
                  push(back.slice(0, -1));
                }}
              >
                <ArrowLeft />
              </button>
              <code>
                {selected.path} · L{selected.line}
              </code>
              <button
                title="Copy path"
                onClick={() => navigator.clipboard.writeText(selected.path)}
              >
                <Copy />
              </button>
            </div>
            {src.data ? (
              <Suspense fallback={<p>Opening editor…</p>}>
                <Code
                  text={src.data.text}
                  path={selected.path}
                  line={selected.line}
                />
              </Suspense>
            ) : (
              <p>{src.error?.message || "Reading snapshot…"}</p>
            )}
          </>
        ) : (
          <p className="pad">Select an indexed file to inspect its source.</p>
        )}
      </section>
      {src.data && (
        <aside>
          <h3>Outline</h3>
          {src.data.findings
            .filter((i) => i.kind !== "unresolved")
            .map((i) => (
              <div key={i.id}>
                <button className="link" onClick={() => open(i)}>
                  {i.name} · L{i.line}
                </button>
                <small>{i.kind}</small>
              </div>
            ))}
          {selected?.id && (
            <button onClick={() => go("Architecture", selected, selected.id)}>
              Show references
            </button>
          )}
        </aside>
      )}
    </div>
  );
}
export function Inventory({ base, repo }: Props) {
  const { go, page, selected, select } = useUI();
  const routes = page === "API Explorer",
    impact = page === "Impact",
    deps = page === "Dependencies";
  const [q, search] = useState(""),
    [kind, setKind] = useState(routes ? "endpoint" : deps ? "dependency" : ""),
    [language, setLanguage] = useState(""),
    [offset, skip] = useState(0);
  const [method, verb] = useState(""),
    [fw, platform] = useState("");
  const query = useData<Item[]>(
    base +
      "/search?q=" +
      enc(q) +
      "&kind=" +
      (kind === "text" ? "" : kind) +
      "&content=" +
      (kind === "text") +
      "&language=" +
      enc(language) +
      "&offset=" +
      offset +
      "&method=" +
      method +
      "&framework=" +
      fw,
    kind !== "text" || !!q,
  );
  return (
    <div className="workspace">
      <section className="pad">
        <h1>
          {impact
            ? "Choose a starting point"
            : routes
              ? "API Explorer"
              : deps
                ? "Package inventory"
                : "Search"}
        </h1>
        <p>
          {routes
            ? "Declared routes and handlers · Static evidence only"
            : impact
              ? "Trace potential dependents through the indexed graph."
              : deps
                ? "Declared and resolved versions from manifests and lockfiles."
                : "Find a file, symbol, qualified name or text snippet."}
        </p>
        <div className="tools plain">
          <Search />
          <input
            autoFocus
            placeholder={routes ? "Filter endpoints…" : "Search repository…"}
            value={q}
            onChange={(e) => {
              search(e.target.value);
              skip(0);
            }}
          />
          {routes ? (
            <>
              <select
                aria-label="Method"
                value={method}
                onChange={(e) => {
                  verb(e.target.value);
                  skip(0);
                }}
              >
                {[
                  "",
                  "GET",
                  "POST",
                  "PUT",
                  "PATCH",
                  "DELETE",
                  "HEAD",
                  "OPTIONS",
                ].map((x) => (
                  <option key={x} value={x}>
                    {x || "All methods"}
                  </option>
                ))}
              </select>
              <select
                value={fw}
                onChange={(e) => {
                  platform(e.target.value);
                  skip(0);
                }}
              >
                {["", "FastAPI", "Flask", "Express", "Spring MVC"].map((x) => (
                  <option key={x} value={x}>
                    {x || "All frameworks"}
                  </option>
                ))}
              </select>
              <ExportButton base={base} format="openapi" ext="json" />
            </>
          ) : (
            !deps && (
              <>
                <select
                  value={kind}
                  onChange={(e) => {
                    setKind(e.target.value);
                    skip(0);
                  }}
                >
                  {[
                    "",
                    ...Object.keys(repo.summary!.kinds),
                    ...(impact ? [] : ["text"]),
                  ].map((k) => (
                    <option key={k} value={k}>
                      {k === "text" ? "Source text" : k || "All types"}
                    </option>
                  ))}
                </select>
                <select
                  value={language}
                  onChange={(e) => {
                    setLanguage(e.target.value);
                    skip(0);
                  }}
                >
                  {["", ...Object.keys(repo.summary!.languages)].map((k) => (
                    <option key={k} value={k}>
                      {k || "All languages"}
                    </option>
                  ))}
                </select>
              </>
            )
          )}
        </div>
        {query.error?.message}
        {query.data?.map((n) => (
          <button
            className="result"
            key={n.id}
            onClick={() =>
              impact
                ? go("Impact", n, n.id)
                : n.kind === "text"
                  ? go("Source", n)
                  : select(n)
            }
          >
            <span className="tag">{n.meta.method || n.kind}</span>
            <div>
              <strong>{n.meta.full || n.name}</strong>
              <code>
                {n.path} · L{n.line}
              </code>
              {n.snippet && <code>{n.snippet}</code>}
            </div>
            <span className="space" />
            <small>
              {n.meta.handler ||
                n.meta.declared ||
                n.meta.resolved ||
                n.meta.language}
            </small>
            <small>{n.meta.framework || n.status}</small>
            <ArrowUpRight />
          </button>
        ))}
        {!query.data?.length && (
          <p>{query.isFetching ? "Searching…" : "No matching results."}</p>
        )}
        <Pager offset={offset} count={query.data?.length} skip={skip} />
      </section>
      {selected && <Inspector item={selected} base={base} />}
    </div>
  );
}
function ExportButton({
  base,
  format,
  ext,
}: {
  base: string;
  format: string;
  ext: string;
}) {
  const [error, fail] = useState("");
  async function save() {
    try {
      const r = await fetch("/api/v1" + base + "/export?format=" + format, {
        headers: { Authorization: "Bearer " + token },
      });
      if (!r.ok) throw Error("Export failed");
      download("stacklens-" + format + "." + ext, await r.text());
    } catch {
      fail("Export unavailable");
    }
  }
  return (
    <button onClick={save}>
      <Download />
      {format}
      {error}
    </button>
  );
}
function Dependencies(props: Props) {
  const [tab, setTab] = useState("Imports"),
    [offset, skip] = useState(0);
  const data = useData<{
    counts: { id: string; incoming: number; outgoing: number; path: string }[];
    cycles: string[][];
  }>(props.base + "/dependencies?offset=" + offset, tab === "Coupling");
  const { go } = useUI();
  return (
    <section className="canvas">
      <div className="tools">
        {["Imports", "Packages", "Coupling"].map((t) => (
          <button
            key={t}
            className={tab === t ? "active" : ""}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Imports" ? (
        <Explorer base={props.base} />
      ) : tab === "Packages" ? (
        <Inventory {...props} />
      ) : (
        <div className="pad">
          <h2>Import cycles · {props.repo.summary?.cycles}</h2>
          {data.data?.cycles.map((c, i) => (
            <p key={i}>{c.join(" · ")}</p>
          ))}
          <h2>File dependencies</h2>
          <p>
            Sorted by incoming imports. Isolated files are orphan candidates.
          </p>
          {data.data?.counts.map((n) => (
            <button
              className="result"
              key={n.id}
              onClick={() => go("Architecture", undefined, n.id)}
            >
              {n.path}
              <span className="space" />
              {n.incoming} in · {n.outgoing} out{" "}
              {!n.incoming && !n.outgoing && "· isolated"}
            </button>
          ))}
          <Pager
            offset={offset}
            count={data.data?.counts.length}
            size={100}
            skip={skip}
          />
        </div>
      )}
    </section>
  );
}
function Ask({ base }: Props) {
  type Evidence = {
    id: string;
    path: string;
    line: number;
    end: number;
    snippet: string;
  };
  type Bundle = { digest: string; evidence: Evidence[] };
  const config = useData<{
    provider: string;
    model: string;
    external: boolean;
  }>("/provider").data;
  const [question, edit] = useState(""),
    [bundle, preview] = useState<Bundle>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [answers, show] = useState<{ text: string; citations: Evidence[] }[]>();
  const controller = useRef<AbortController | null>(null);
  const { go } = useUI();
  async function send(approved: boolean) {
    controller.current = new AbortController();
    wait(true);
    fail("");
    try {
      if (approved)
        show(
          await api(
            base + "/ask",
            { question, digest: bundle?.digest, consent: true },
            "POST",
            controller.current.signal,
          ),
        );
      else preview(await api(base + "/preview", { question }));
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const cite = (r: Evidence) => (
    <button
      className="link"
      key={r.id}
      onClick={() => go("Source", treeItem(r.path, r.line))}
    >
      {r.id} · {r.path} L{r.line}–{r.end}
    </button>
  );
  return (
    <section className="pad narrow">
      <h1>Ask StackLens</h1>
      <p>
        {!config || config.provider === "off"
          ? "AI is off. Preview evidence locally, or configure a provider in the server environment."
          : config.provider + " · " + config.model}
      </p>
      <div className="stack">
        <textarea
          disabled={busy}
          value={question}
          maxLength={500}
          placeholder="Where is the order handler defined?"
          onChange={(e) => {
            edit(e.target.value);
            preview(undefined);
            show(undefined);
          }}
        />
        <button disabled={!question.trim() || busy} onClick={() => send(false)}>
          Preview local evidence
        </button>
        {bundle && (
          <>
            <h3>Selected snippets</h3>
            {!bundle.evidence.length && (
              <p>Insufficient evidence. Try an exact symbol name.</p>
            )}
            {bundle.evidence.map((r) => (
              <div key={r.id}>
                {cite(r)}
                <code>{r.snippet}</code>
              </div>
            ))}
            {!!bundle.evidence.length &&
              config &&
              config.provider !== "off" && (
                <>
                  <p>
                    {config.external
                      ? "Your question and these snippets will leave this machine and be sent to " +
                        config.provider +
                        ". Review for secrets before approving."
                      : "Your question and these snippets go to local Ollama. Use a local-only model."}
                  </p>
                  <button disabled={busy} onClick={() => send(true)}>
                    Approve and send
                  </button>
                </>
              )}
          </>
        )}
        {busy && (
          <button onClick={() => controller.current?.abort()}>Cancel</button>
        )}
        {error && <p role="alert">{error}</p>}
        {answers && !answers.length && <p>Insufficient cited evidence.</p>}
        {answers?.map((a, i) => (
          <div key={i}>
            <p>{a.text}</p>
            {a.citations.map(cite)}
          </div>
        ))}
      </div>
    </section>
  );
}
export function Views(props: Props) {
  const { base, repo, jobs } = props;
  const { page, focus, go } = useUI();
  const health = useData<{ roots: string[]; limits: Record<string, number> }>(
    "/health",
  );
  const [confirm, setConfirm] = useState(false);
  const s = repo.summary;
  if (page === "Settings")
    return (
      <div className="pad narrow">
        <h1>Workspace settings</h1>
        <div className="box">
          <h3>
            <ShieldCheck /> Local access
          </h3>
          <p>Approved roots · {health.data?.roots.join(", ") || "CLI only"}</p>
          <code>{JSON.stringify(health.data?.limits, null, 2)}</code>
          <p>
            Set ingestion limits in the server environment. AI is opt-in.
            Preview data in Ask StackLens.
          </p>
        </div>
        <div className="box">
          <h3>Remove {repo.name}</h3>
          <p>
            Deletes the index and any managed import copy. Local working
            directories stay intact.
          </p>
          <button
            onClick={async () => {
              if (!confirm) return setConfirm(true);
              await api(base, undefined, "DELETE");
              location.reload();
            }}
          >
            {confirm ? "Confirm removal" : "Remove repository"}
          </button>
        </div>
      </div>
    );
  if (!s) return null;
  if (
    page === "Architecture" ||
    page === "Database" ||
    (page === "Impact" && focus)
  )
    return <Explorer base={base} />;
  if (page === "Dependencies") return <Dependencies {...props} />;
  if (page === "Source") return <Source {...props} />;
  if (page === "Ask StackLens") return <Ask {...props} />;
  if (page === "Documentation")
    return (
      <div className="pad">
        <h1>Documentation and export</h1>
        <p>
          Download the current static snapshot. No repository files are
          modified.
        </p>
        <div className="tools plain">
          {Object.entries({
            markdown: "md",
            json: "json",
            mermaid: "mmd",
            graphml: "graphml",
            openapi: "json",
          }).map(([format, ext]) => (
            <ExportButton key={format} {...{ format, ext, base }} />
          ))}
        </div>
        <div className="box">
          <h2>{repo.name}</h2>
          <p>
            {s.frameworks.join(" · ")} · {s.files} files · {s.edges}{" "}
            relationships
          </p>
          <p>
            Markdown includes entry points, file roles, endpoints, models and
            dependencies. Mermaid shows file imports. Use the graph toolbar for
            SVG.
          </p>
        </div>
      </div>
    );
  if (page === "Diagnostics")
    return (
      <div className="pad">
        <h1>Analysis diagnostics</h1>
        <p>
          {s.unresolved} unresolved links · {s.warnings.length} recorded
          warnings · dynamic dispatch and runtime wiring may be missing.
        </p>
        {s.warnings.map((w, i) => (
          <button
            className="link"
            key={i}
            onClick={() => go("Source", treeItem(w.path))}
          >
            {w.path} · {w.message}
          </button>
        ))}
        <History key={base} base={base} />
        <h2>Analysis attempts</h2>
        {jobs.map((j) => (
          <div key={j.id} className="pair">
            {new Date(j.started * 1000).toLocaleString()}
            <span>{j.state}</span>
            {j.error ||
              (j.report &&
                j.report.files +
                  " files · " +
                  j.report.reused +
                  " cached · " +
                  j.report.seconds +
                  " s")}
          </div>
        ))}
        <h2>Current changes since previous snapshot</h2>
        {Array.from(
          new Set([
            ...s.changes.added,
            ...s.changes.modified,
            ...(s.changes.unstaged || []),
          ]),
        ).map((path) => (
          <button
            className="link"
            key={path}
            onClick={async () => {
              const file = (
                await api<Graph>(base + "/graph?q=" + enc(path))
              ).nodes.find((n) => n.path === path);
              if (file) go("Impact", file, file.id);
            }}
          >
            {path} · Explore impact
          </button>
        ))}
        <code>{JSON.stringify(s.changes, null, 2)}</code>
      </div>
    );
  return <Inventory {...props} />;
}
