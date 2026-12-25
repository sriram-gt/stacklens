import { PieChart, Pie } from "recharts";
import { ArrowUpRight, GitBranch, Clock3, FileCode2 } from "lucide-react";
import { useUI, useData, type Repo, type Item } from "./client";
import { distribution, indexed } from "./metrics";
export default function Overview({ repo, base }: { repo: Repo; base: string }) {
  const { go } = useUI();
  const s = repo.summary!;
  const langs = distribution(s.languages);
  const entries = useData<Item[]>(base + "/architecture");
  const stats = [
    ["Indexed files", indexed(s.coverage), "Source"],
    [
      "Symbols",
      Object.entries(s.kinds)
        .filter(([k]) =>
          ["function", "class", "interface", "method", "type"].includes(k),
        )
        .reduce((a, [, b]) => a + b, 0),
      "Search",
    ],
    ["API endpoints", s.kinds.endpoint || 0, "API Explorer"],
    ["Data models", s.kinds.model || 0, "Database"],
  ] as const;
  return (
    <div className="pad overview">
      <div className="row spread">
        <div>
          <h1>{repo.name}</h1>
          <code>{repo.root}</code>
        </div>
        <button className="primary" onClick={() => go("Architecture")}>
          Explore architecture <ArrowUpRight />
        </button>
      </div>
      <div className="stats">
        {stats.map(([label, v, target]) => (
          <button onClick={() => go(target)} key={label}>
            <div>
              <small>{label}</small>
              <strong>{v}</strong>
            </div>
            <ArrowUpRight />
          </button>
        ))}
      </div>
      <div className="split">
        <div className="box">
          <h3>Analysis summary</h3>
          <p className="row">
            <Clock3 />
            {new Date(s.date * 1000).toLocaleString()} · {s.seconds}s ·{" "}
            {s.reused} cached
          </p>
          <p className="row">
            <GitBranch />
            {s.revision?.slice(0, 9) || "Local snapshot"}
          </p>
          <div>
            {s.frameworks.map((f) => (
              <span key={f} className="tag">
                {f}
              </span>
            ))}
          </div>
          <div className="pair">
            Knowledge graph
            <code>
              {s.nodes} nodes · {s.edges} edges
            </code>
          </div>
          <div className="pair">
            Imports
            <code>
              {s.cycles} cycles · {s.kinds.dependency || 0} package records
            </code>
          </div>
          <button className="link" onClick={() => go("Diagnostics")}>
            {s.unresolved} unresolved links · {s.warnings.length} warnings{" "}
            <ArrowUpRight />
          </button>
        </div>
        <div className="box">
          <h3>Language distribution</h3>
          <div className="row">
            <PieChart width={155} height={155}>
              <Pie
                data={langs}
                dataKey="value"
                innerRadius={43}
                outerRadius={69}
                stroke="#13171e"
                strokeWidth={3}
                isAnimationActive={false}
              />
            </PieChart>
            <div className="space">
              {langs.map((x) => (
                <div className="row legend" key={x.name}>
                  <i style={{ background: x.fill }} />
                  {x.name}
                  <div className="space" />
                  <code>{x.value}</code>
                </div>
              ))}
            </div>
          </div>
          <p>
            {s.files} discovered · {s.coverage.analyzed || 0} analyzed ·{" "}
            {s.files - indexed(s.coverage)} skipped
          </p>
        </div>
      </div>
      <div className="box">
        <h3>Architecture signals</h3>
        {entries.data?.map((n) => (
          <button className="result" key={n.id} onClick={() => go("Source", n)}>
            <FileCode2 />
            <code>{n.path}</code>
            <span className="space" />
            {n.meta.roles?.join(" · ")}
            <ArrowUpRight />
          </button>
        ))}
        {entries.data && !entries.data.length && (
          <p>No known entry points or framework roles detected.</p>
        )}
      </div>
      <div className="box">
        <h3>File coverage</h3>
        {Object.entries(s.coverage).map(([name, count]) => (
          <div key={name} className="pair">
            {name}
            <code>{count}</code>
          </div>
        ))}
      </div>
    </div>
  );
}
