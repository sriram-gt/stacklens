import { useState, useEffect, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useMutation,
} from "@tanstack/react-query";
import {
  Layers,
  PanelLeft,
  Search,
  FolderGit2,
  Plus,
  LayoutGrid,
  Network,
  Waypoints,
  Database,
  Workflow,
  FileText,
  Settings2,
  Activity,
  Sparkles,
  RefreshCw,
  ChevronRight,
  ShieldCheck,
  Boxes,
  CodeXml,
  GitBranch,
  Archive,
  FolderOpen,
  ArrowUpRight,
} from "lucide-react";
import {
  useUI,
  terminal,
  api,
  useData,
  type Repo,
  type Submission,
  type Job,
} from "./client";
import { Views } from "./Views";
import "@fontsource-variable/inter";
import "./style.css";
const Overview = lazy(() => import("./Overview"));
const client = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});
const navigation = [
  ["Overview", LayoutGrid],
  ["Architecture", Network],
  ["Dependencies", Boxes],
  ["API Explorer", Waypoints],
  ["Database", Database],
  ["Source", CodeXml],
  ["Search", Search],
  ["Impact", Workflow],
  ["Documentation", FileText],
  ["Ask StackLens", Sparkles],
  ["Diagnostics", Activity],
  ["Settings", Settings2],
] as const;
type Health = {
  roots: string[];
  example: boolean;
  limits: Record<string, number>;
};
function Import({ submit }: { submit: (job: Submission) => void }) {
  const [kind, setKind] = useState("local"),
    [location, setLocation] = useState(""),
    [file, setFile] = useState<File>();
  const health = useData<Health>("/health");
  const upload = useMutation({
    mutationFn: (example: boolean) =>
      example
        ? api<Submission>("/repos", { kind: "example" })
        : kind === "zip"
          ? api<Submission>("/zip", file)
          : api<Submission>("/repos", { kind, location }),
    onSuccess: submit,
  });
  return (
    <div className="pad narrow">
      <h1>Import repository</h1>
      <p>Index a snapshot locally to explore its structure and source.</p>
      <div className="box stack">
        <div className="row">
          {(
            [
              ["local", "Local folder", FolderOpen],
              ["git", "Public Git", GitBranch],
              ["zip", "ZIP archive", Archive],
            ] as const
          ).map(([k, label, Icon]) => (
            <button
              className={kind === k ? "active" : ""}
              key={k}
              onClick={() => {
                setKind(k);
                setLocation("");
              }}
            >
              <Icon />
              {label}
            </button>
          ))}
        </div>
        {kind === "zip" ? (
          <input
            type="file"
            accept=".zip"
            onChange={(e) => setFile(e.target.files?.[0])}
          />
        ) : (
          <>
            <label>
              {kind === "git"
                ? "HTTPS URL · GitHub, GitLab or Bitbucket"
                : "Absolute directory path"}
            </label>
            <input
              aria-label="Location"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder={
                kind === "git"
                  ? "https://github.com/owner/project"
                  : health.data?.roots[0] || "Start serve with --allow ROOT"
              }
            />
          </>
        )}
        {kind === "local" && (
          <small>
            Approved roots ·{" "}
            {health.data?.roots.join(", ") ||
              "None. Register with stacklens analyze PATH or serve --allow ROOT."}
          </small>
        )}
        <button
          className="primary"
          disabled={upload.isPending || !(kind === "zip" ? file : location)}
          onClick={() => upload.mutate(false)}
        >
          Import and analyze <ChevronRight />
        </button>
        {upload.error && <p role="alert">{upload.error.message}</p>}
      </div>
      {health.data?.example && (
        <div className="box row spread">
          <div>
            <h3>Harbor · Example repository</h3>
            <p>Explore the included full-stack application.</p>
          </div>
          <button
            disabled={upload.isPending}
            onClick={() => upload.mutate(true)}
          >
            Analyze example <ArrowUpRight />
          </button>
        </div>
      )}
    </div>
  );
}
function App() {
  const { page, go } = useUI();
  const [rid, choose] = useState(localStorage.getItem("repo") || ""),
    [small, shrink] = useState(() => window.innerWidth <= 950);
  const repos = useData<Repo[]>("/repos");
  const repo = repos.data?.find((r) => r.id === rid) || repos.data?.[0];
  const base = "/repos/" + repo?.id;
  const jobs = useData<Job[]>(base + "/jobs", !!repo, 1200);
  const [tracking, track] = useState<Submission>();
  const job = tracking
    ? jobs.data?.find((j) => j.id === tracking.job)
    : jobs.data?.[0];
  const active = job && !terminal.includes(job.state);
  function switchRepo(id: string) {
    track(undefined);
    choose(id);
    localStorage.setItem("repo", id);
    go("Overview");
  }
  function submit(s: Submission) {
    switchRepo(s.repo);
    track(s);
    go("Progress");
    client.invalidateQueries();
  }
  const run = useMutation({
    mutationFn: () => api<Submission>(base + "/jobs", {}),
    onSuccess: submit,
  });
  useEffect(() => {
    if (!job || !terminal.includes(job.state)) return;
    let valid = true;
    client.invalidateQueries().then(() => {
      if (valid && tracking) {
        track(undefined);
        if (
          useUI.getState().page === "Progress" &&
          ["completed", "warnings"].includes(job.state)
        )
          go("Overview");
      }
    });
    return () => {
      valid = false;
    };
  }, [job?.id, job?.state, tracking, go]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        go("Search");
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [go]);
  if (repos.error)
    return (
      <div className="pad">
        <h1>StackLens</h1>
        <p role="alert">{repos.error.message}</p>
        <p>Open the private link printed by stacklens serve.</p>
        <button onClick={() => repos.refetch()}>Retry</button>
      </div>
    );
  const summary = repo?.summary;
  const title = page === "Import" || !repo ? "Import repository" : page;
  return (
    <div className={"shell " + (small ? "compact" : "")}>
      <a className="skip-link" href="#workspace-main">
        Skip navigation
      </a>
      <nav id="workspace-nav" aria-label="Workspace navigation">
        <div className="brand">
          <Layers />
          <b>StackLens</b>
        </div>
        <div className="row repo">
          <FolderGit2 />
          <select
            aria-label="Repository"
            value={repo?.id || ""}
            onChange={(e) => switchRepo(e.target.value)}
          >
            {repos.data?.map((r) => (
              <option value={r.id} key={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
        <button
          onClick={() => go("Import")}
          title="Import"
          aria-label="Import repository"
        >
          <Plus />
          <span>Import repository</span>
        </button>
        {navigation.map(([name, Icon], i) => (
          <div key={name}>
            {[0, 2, 8, 10].includes(i) && (
              <small>
                {
                  (
                    {
                      0: "Workspace",
                      2: "Explore",
                      8: "Knowledge",
                      10: "System",
                    } as Record<number, string>
                  )[i]
                }
              </small>
            )}
            <button
              title={name}
              aria-label={name}
              aria-current={page === name ? "page" : undefined}
              disabled={
                !summary && name !== "Diagnostics" && name !== "Settings"
              }
              className={page === name ? "active" : ""}
              onClick={() => go(name)}
            >
              <Icon />
              <span>{name}</span>
            </button>
          </div>
        ))}
        <div className="space" />
        <small className="row">
          <ShieldCheck />
          Local workspace
        </small>
      </nav>
      <main id="workspace-main" tabIndex={-1}>
        <header>
          <button
            aria-label="Toggle sidebar"
            aria-expanded={!small}
            aria-controls="workspace-nav"
            onClick={() => shrink((value) => !value)}
          >
            <PanelLeft />
          </button>
          <span>{repo?.name || "Workspace"}</span>
          <ChevronRight />
          <b>{title}</b>
          <div className="space" />
          <button onClick={() => go("Search")} disabled={!summary}>
            <Search />
            Search <kbd>Ctrl K</kbd>
          </button>
          {repo && (
            <button
              onClick={() => (active ? go("Progress") : run.mutate())}
              disabled={run.isPending}
            >
              <RefreshCw />
              {active ? job.state : "Reanalyze"}
            </button>
          )}
        </header>
        {job &&
          ["failed", "cancelled", "interrupted"].includes(job.state) &&
          page !== "Progress" &&
          page !== "Import" && (
            <button onClick={() => go("Progress")}>
              Last job {job.state} · View details
            </button>
          )}
        {run.error && <p role="alert">{run.error.message}</p>}
        {repos.isPending ? (
          <p>Opening workspace…</p>
        ) : !repo || page === "Import" ? (
          <Import submit={submit} />
        ) : page === "Progress" || (!summary && page !== "Settings") ? (
          <div className="pad narrow">
            <h1>Analysis · {job?.state || "Connecting…"}</h1>
            {job && (
              <div className="box stack">
                <progress
                  aria-label="Analysis progress"
                  value={job.total ? job.done : undefined}
                  max={job.total || 1}
                />
                <code>
                  {job.done} {job.total ? " / " + job.total : ""}{" "}
                  {job.state === "cloning" ? "bytes" : "items"}
                </code>
                <p role="alert">{job.error}</p>
                {active ? (
                  <button
                    onClick={() => api("/jobs/" + job.id + "/cancel", {})}
                  >
                    Cancel analysis
                  </button>
                ) : (
                  <button onClick={() => go("Import")}>
                    Import repository
                  </button>
                )}
              </div>
            )}
          </div>
        ) : (
          <Workspace
            key={base + page + useUI.getState().focus}
            repo={repo}
            base={base}
            jobs={jobs.data || []}
          />
        )}
      </main>
    </div>
  );
}
function Workspace({
  repo,
  base,
  jobs,
}: {
  repo: Repo;
  base: string;
  jobs: Job[];
}) {
  const { page } = useUI();
  return page === "Overview" ? (
    <Suspense fallback={<p>Loading overview…</p>}>
      <Overview repo={repo} base={base} />
    </Suspense>
  ) : (
    <Views {...{ repo, base, jobs }} />
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <App />
  </QueryClientProvider>,
);
