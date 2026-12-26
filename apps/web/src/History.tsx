import { useState } from "react";
import { enc, useData } from "./client";

type Snapshot = {
  id: string;
  date: number;
  revision: string | null;
  files: number;
  nodes: number;
  edges: number;
};
const groups = [
  ["added", "Added paths"],
  ["modified", "Modified paths"],
  ["removed", "Removed paths"],
  ["unstaged", "Git unstaged paths"],
] as const;
type PathSample = { paths: string[]; partial: boolean } | null;
type SnapshotDetail = Snapshot & {
  version: string | number | null;
  previous: string | null;
  reused: number | null;
  cycles: number | null;
  unresolved: number | null;
  changes: Record<(typeof groups)[number][0], PathSample>;
};
const formatDate = (date: number) => new Date(date * 1000).toLocaleString();

function SnapshotDetails({ base, id }: { base: string; id: string }) {
  const detail = useData<SnapshotDetail>(base + "/snapshots/" + enc(id));
  if (detail.error)
    return (
      <p role="alert">Snapshot details unavailable. {detail.error.message}</p>
    );
  if (!detail.data) return <p role="status">Loading snapshot details…</p>;
  const s = detail.data;
  return (
    <div>
      <h3>Selected snapshot</h3>
      <p>
        {formatDate(s.date)} · {s.files} files · {s.nodes} nodes · {s.edges}{" "}
        edges
      </p>
      <dl>
        <dt>Git revision</dt>
        <dd>
          <code>{s.revision ?? "Unavailable"}</code>
        </dd>
        <dt>Previous Git revision</dt>
        <dd>
          <code>{s.previous ?? "Unavailable"}</code>
        </dd>
        <dt>Analyzer version</dt>
        <dd>{s.version ?? "Unavailable"}</dd>
        <dt>Reused files · cycles · unresolved links</dt>
        <dd>
          {s.reused ?? "Unavailable"} · {s.cycles ?? "Unavailable"} ·{" "}
          {s.unresolved ?? "Unavailable"}
        </dd>
      </dl>
      <h3>Retained change samples</h3>
      <p>
        Relative paths reported at analysis time. Samples may omit entries; no
        historical source or graph is available.
      </p>
      {groups.map(([key, label]) => {
        const sample = s.changes[key];
        return (
          <section key={key} aria-label={label}>
            <h3>{label}</h3>
            {!sample ? (
              <p>Unavailable.</p>
            ) : (
              <>
                {sample.partial && (
                  <p>Partial sample · additional paths omitted.</p>
                )}
                {sample.paths.length ? (
                  <ul>
                    {sample.paths.map((path, i) => (
                      <li key={i}>
                        <code>{path}</code>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>
                    {sample.partial ? "No paths retained." : "None reported."}
                  </p>
                )}
              </>
            )}
          </section>
        );
      })}
    </div>
  );
}

export function History({ base }: { base: string }) {
  const [chosen, choose] = useState("");
  const query = useData<Snapshot[]>(base + "/snapshots");
  const records = query.data ?? [];
  // An entry can age out after another analysis; never request or display it
  // as though it were retained. The parent remounts this panel on repo change.
  const selected = records.some((r) => r.id === chosen)
    ? chosen
    : records[0]?.id;
  return (
    <section className="box" aria-labelledby="snapshot-history-heading">
      <h2 id="snapshot-history-heading">Retained snapshots</h2>
      <p>
        Metadata only · latest 20 published analyses per repository. Browsing
        does not change the current source or graph.
      </p>
      <div className="tools plain">
        <button onClick={() => query.refetch()} disabled={query.isFetching}>
          Refresh snapshots
        </button>
        <span role="status">
          {query.isFetching ? "Loading retained snapshots…" : ""}
        </span>
      </div>
      {query.error ? (
        <p role="alert">Snapshot history unavailable. {query.error.message}</p>
      ) : query.isSuccess && !records.length ? (
        <p>No retained snapshots yet.</p>
      ) : selected ? (
        <>
          <div className="stack">
            <label htmlFor="retained-snapshot">Retained snapshot</label>
            <select
              id="retained-snapshot"
              style={{ maxWidth: "100%" }}
              value={selected}
              onChange={(e) => choose(e.target.value)}
            >
              {records.map((r, i) => (
                <option key={r.id} value={r.id}>
                  {i === 0 ? "Latest · " : ""}
                  {formatDate(r.date)} ·{" "}
                  {r.revision?.slice(0, 10) ?? "No revision"} · {r.files} files
                  · {r.nodes} nodes
                </option>
              ))}
            </select>
          </div>
          {chosen && chosen !== selected && (
            <p role="status">
              Previous selection no longer retained; showing latest.
            </p>
          )}
          <SnapshotDetails base={base} id={selected} />
        </>
      ) : null}
    </section>
  );
}
