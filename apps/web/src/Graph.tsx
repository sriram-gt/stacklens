import { useState, useMemo } from "react";
import {
  ReactFlow,
  Handle,
  Position,
  MiniMap,
  Controls,
  Background,
  MarkerType,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import dagre from "@dagrejs/dagre";
import {
  Code2,
  Database,
  FileCode2,
  Boxes,
  Waypoints,
  ArrowRightLeft,
  Focus,
  ArrowUpRight,
  Network,
  Expand,
  Download,
} from "lucide-react";
import { useUI, useData, enc, download, type Item, type Graph } from "./client";
import "@xyflow/react/dist/style.css";

const colors: Record<string, string> = {
  file: "#64b5ff",
  endpoint: "#41d5b1",
  class: "#ce92ff",
  function: "#e9b764",
  method: "#f59573",
  model: "#b099ff",
  module: "#5ec7e7",
  unresolved: "#939eb1",
  dependency: "#e59bb8",
};
function Card({
  data,
  selected,
}: NodeProps<Node<{ n: Item; vertical: boolean; expanded: boolean }>>) {
  const { n, vertical, expanded } = data,
    Icon =
      n.kind === "model"
        ? Database
        : n.kind === "endpoint"
          ? Waypoints
          : n.kind === "file"
            ? FileCode2
            : n.kind === "module"
              ? Boxes
              : Code2;
  return (
    <div
      className={"node " + (selected ? "picked" : "")}
      style={{ borderLeftColor: colors[n.kind] }}
    >
      <Handle
        type="target"
        position={vertical ? Position.Top : Position.Left}
      />
      <div className="row">
        <Icon color={colors[n.kind]} />
        <strong title={n.name}>{n.name}</strong>
      </div>
      <small>
        {n.meta.language || n.meta.framework || n.kind} ·{" "}
        {n.meta.roles?.[0] ||
          n.meta.table ||
          (n.meta.members && n.meta.members + " files") ||
          n.status}
      </small>
      {expanded &&
        n.meta.columns?.map((c) => (
          <div key={c.name} className="column">
            {c.primary ? "PK " : c.foreign ? "FK " : ""}
            {c.name} <span>{c.type}</span>
          </div>
        ))}
      <Handle
        type="source"
        position={vertical ? Position.Bottom : Position.Right}
      />
    </div>
  );
}
const types = { card: Card };
export function Inspector({ item, base }: { item: Item; base: string }) {
  const { go, select } = useUI();
  const near = useData<Graph>(
    base +
      "/graph?mode=all&depth=" +
      (item.kind === "endpoint" ? 5 : 1) +
      "&focus=" +
      item.id,
    !item.source && item.kind !== "module" && item.kind !== "text",
  );
  return (
    <aside>
      <div className="row spread">
        <h3>Inspector</h3>
        <button aria-label="Close inspector" onClick={() => select()}>
          ×
        </button>
      </div>
      <span className="tag">{item.kind}</span>
      <h2>{item.name}</h2>
      <code>
        {item.path} {item.path && "· L" + item.line}
      </code>
      <p>{item.status}</p>
      {item.path && (
        <button onClick={() => go("Source", item)}>
          <ArrowUpRight />
          View source
        </button>
      )}
      {!item.source && !["module", "text"].includes(item.kind) && (
        <>
          <button onClick={() => go("Architecture", item, item.id)}>
            <Focus />
            Neighborhood
          </button>
          <button onClick={() => go("Impact", item, item.id)}>
            <Network />
            Explore impact
          </button>
        </>
      )}
      {Object.entries(item.meta).map(
        ([k, v]) =>
          v != null &&
          String(v) && (
            <div className="pair" key={k}>
              <small>{k}</small>
              <code>
                {typeof v === "object" ? JSON.stringify(v, null, 2) : String(v)}
              </code>
            </div>
          ),
      )}
      {near.data && (
        <>
          <h3>Relationships</h3>
          {item.kind === "endpoint" &&
            near.data.nodes
              .filter((n) => n.kind === "model")
              .map((n) => (
                <button key={n.id} onClick={() => select(n)}>
                  Related model · {n.name}
                </button>
              ))}
          {near.data.edges
            .filter((e) => e.source === item.id || e.target === item.id)
            .map((e) => {
              const other = near.data.nodes.find(
                (n) => n.id === (e.source === item.id ? e.target : e.source),
              );
              return (
                other && (
                  <button
                    key={e.id}
                    className="link"
                    onClick={() => select(other)}
                  >
                    {e.source === item.id ? "→" : "←"} {e.kind.toLowerCase()} ·{" "}
                    {other.name}
                  </button>
                )
              );
            })}
        </>
      )}
    </aside>
  );
}
export function Explorer({ base }: { base: string }) {
  const { page, selected, select, focus, go } = useUI();
  const [mode, setMode] = useState(
    page === "Database" ? "schema" : page === "Impact" ? "impact" : "files",
  );
  const [depth, setDepth] = useState(2),
    [vertical, flip] = useState(false),
    [expanded, expand] = useState(true),
    [list, setList] = useState(false),
    [showLabels, setShowLabels] = useState(true);
  const [q, filter] = useState(""),
    [kind, setKind] = useState(""),
    [relation, setRel] = useState(""),
    [offset, skip] = useState(0);
  const path =
    base +
    "/graph?mode=" +
    mode +
    "&focus=" +
    focus +
    "&depth=" +
    depth +
    "&kind=" +
    kind +
    "&relation=" +
    relation +
    "&q=" +
    enc(q) +
    "&offset=" +
    offset;
  const { data, error } = useData<Graph>(path);
  const layout = useMemo(() => {
    if (!data) return [];
    const g = new dagre.graphlib.Graph()
      .setGraph({
        rankdir: vertical ? "TB" : "LR",
        nodesep: 26,
        ranksep: 105,
        marginx: 25,
        marginy: 25,
      })
      .setDefaultEdgeLabel(() => ({}));
    data.nodes.forEach((n) =>
      g.setNode(n.id, {
        width: 210,
        height: 68 + (expanded ? (n.meta.columns?.length || 0) * 24 : 0),
      }),
    );
    data.edges.forEach((e) => {
      if (e.source && e.target && g.hasNode(e.source) && g.hasNode(e.target))
        g.setEdge(e.source, e.target);
    });
    dagre.layout(g);
    return data.nodes.map((n) => {
      const b = g.node(n.id);
      return {
        id: n.id,
        type: "card",
        position: { x: b.x - 105, y: b.y - b.height / 2 },
        data: { n, vertical, expanded },
      };
    });
  }, [data, vertical, expanded]);
  const visibleIds = useMemo(() => new Set(layout.map((n) => n.id)), [layout]);
  const edges =
    data?.edges
      .filter(
        (e) =>
          e.source &&
          e.target &&
          visibleIds.has(e.source) &&
          visibleIds.has(e.target),
      )
      .map((e) => ({
        id: e.id,
        source: e.source!,
        target: e.target!,
        label: showLabels
          ? e.kind.toLowerCase().replaceAll("_", " ")
          : undefined,
        style: {
          stroke: e.status === "confirmed" ? "#577598" : "#cd9859",
          strokeDasharray: e.status === "confirmed" ? "" : "5 4",
        },
        labelBgStyle: { fill: "#111821" },
        labelStyle: { fill: "#b8c5d7", fontSize: 10 },
        markerEnd: { type: MarkerType.ArrowClosed, color: "#7f9bbe" },
      })) || [];
  function svg() {
    const safe = (v: string) =>
      v.replace(/[&<>"]/g, (c) => "&#" + c.charCodeAt(0) + ";");
    const columns = (n: Item) => (expanded ? n.meta.columns || [] : []);
    const width = Math.max(1, ...layout.map((n) => n.position.x + 240)),
      height = Math.max(
        1,
        ...layout.map((n) => n.position.y + 90 + columns(n.data.n).length * 24),
      );
    const links = edges
      .map((e) => {
        const a = layout.find((n) => n.id === e.source)!.position,
          b = layout.find((n) => n.id === e.target)!.position;
        return (
          '<line stroke="#7296cd" x1="' +
          (a.x + 105) +
          '" y1="' +
          (a.y + 30) +
          '" x2="' +
          (b.x + 105) +
          '" y2="' +
          (b.y + 30) +
          '"/>'
        );
      })
      .join("");
    download(
      "stacklens.svg",
      '<svg xmlns="http://www.w3.org/2000/svg" width="' +
        width +
        '" height="' +
        height +
        '">' +
        links +
        layout
          .map(
            ({ position: p, data: { n } }) =>
              '<g transform="translate(' +
              p.x +
              " " +
              p.y +
              ')"><rect width="210" height="' +
              (60 + columns(n).length * 24) +
              '" fill="#17202d" rx="7"/>' +
              [n.name, ...columns(n).map((c) => c.name + " " + c.type)]
                .map(
                  (t, i) =>
                    '<text x="10" y="' +
                    (28 + i * 24) +
                    '" fill="white" font-size="12">' +
                    safe(t) +
                    "</text>",
                )
                .join("") +
              "</g>",
          )
          .join("") +
        "</svg>",
      "image/svg+xml",
    );
  }
  return (
    <div className="workspace">
      <section className="canvas" aria-label="Graph explorer">
        <div className="tools">
          {focus ? (
            <>
              <button onClick={() => go("Architecture")}>All files</button>
              {mode === "impact" && (
                <button onClick={() => go("Impact")}>Change target</button>
              )}
              <label>
                Depth{" "}
                <input
                  type="number"
                  min="1"
                  max="8"
                  value={depth}
                  onChange={(e) =>
                    setDepth(Math.min(8, Math.max(1, +e.target.value)))
                  }
                />
              </label>
            </>
          ) : (
            mode !== "schema" && (
              <select
                aria-label="Graph mode"
                value={mode}
                onChange={(e) => {
                  setMode(e.target.value);
                  skip(0);
                  setKind("");
                }}
              >
                <option value="files">Files</option>
                <option value="modules">Modules</option>
                <option value="all">All entities</option>
              </select>
            )
          )}
          {mode === "all" && (
            <select
              aria-label="Node type"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                skip(0);
              }}
            >
              {[
                "",
                "file",
                "function",
                "method",
                "class",
                "interface",
                "endpoint",
                "model",
                "dependency",
                "unresolved",
              ].map((k) => (
                <option key={k} value={k}>
                  {k || "Node type"}
                </option>
              ))}
            </select>
          )}
          {!focus && (
            <input
              aria-label="Filter graph by name"
              placeholder="Filter by name…"
              value={q}
              onChange={(e) => {
                filter(e.target.value);
                skip(0);
              }}
            />
          )}
          <select
            aria-label="Relationship type"
            value={relation}
            onChange={(e) => {
              setRel(e.target.value);
              skip(0);
            }}
          >
            {[
              "",
              "IMPORTS",
              "DEFINES",
              "EXPORTS",
              "CALLS",
              "REFERENCES",
              "ROUTES_TO",
              "INHERITS",
              "HAS_FOREIGN_KEY",
              "MAPS_TO_TABLE",
              "DEPENDS_ON",
            ].map((k) => (
              <option key={k} value={k}>
                {k || "Relationships"}
              </option>
            ))}
          </select>
          <button
            title="Change layout"
            aria-label="Vertical graph layout"
            aria-pressed={vertical}
            disabled={list}
            onClick={() => flip(!vertical)}
          >
            <ArrowRightLeft />
          </button>
          {mode === "schema" && (
            <button aria-pressed={expanded} onClick={() => expand(!expanded)}>
              <Expand />
              Columns
            </button>
          )}
          <button aria-pressed={list} onClick={() => setList(!list)}>
            Node list
          </button>
          <button
            aria-pressed={showLabels}
            disabled={list}
            onClick={() => setShowLabels(!showLabels)}
          >
            Edge labels
          </button>
          <button onClick={svg} disabled={!layout.length}>
            <Download />
            SVG
          </button>
        </div>
        {!data ? (
          <p>{error?.message || "Loading graph…"}</p>
        ) : !layout.length ? (
          <p className="pad">No matching graph entities.</p>
        ) : list ? (
          <div className="graph-list" aria-label="Visible graph nodes">
            {data.nodes.map((n) => (
              <button
                key={n.id}
                className="result"
                aria-pressed={selected?.id === n.id}
                onClick={() => select(n)}
              >
                <span className="tag">{n.kind}</span>
                <div>
                  <strong>{n.name}</strong>
                  <code>
                    {n.path} {n.path && "· L" + n.line}
                  </code>
                </div>
                <small>{n.status}</small>
              </button>
            ))}
          </div>
        ) : (
          <ReactFlow
            key={path + vertical + expanded}
            forceColorMode="dark"
            nodes={layout.map((n) => ({
              ...n,
              selected: n.id === selected?.id || n.id === focus,
            }))}
            edges={edges}
            nodeTypes={types}
            nodesDraggable={false}
            nodesConnectable={false}
            onNodeClick={(_, n) => select(n.data.n)}
            onEdgeClick={(_, e) =>
              select(data.edges.find((x) => x.id === e.id))
            }
            onPaneClick={() => select()}
            fitView
            fitViewOptions={{ maxZoom: 1.12, padding: "40px" }}
            minZoom={0.03}
          >
            <Background gap={21} color="#354253" />
            <Controls showInteractive={false} />
            <MiniMap
              pannable
              zoomable
              nodeColor="#536f91"
              maskColor="#0a101965"
            />
          </ReactFlow>
        )}
        {mode === "impact" && selected && data && data.paths[selected.id] && (
          <div className="tools">
            Path ·{" "}
            {data.paths[selected.id]
              .map((k) => data.nodes.find((n) => n.id === k)?.name)
              .join(" → ")}{" "}
            ·{" "}
            {data.paths[selected.id].length === 1
              ? "Starting point"
              : data.paths[selected.id].length === 2
                ? "Direct"
                : "Potential indirect impact"}
          </div>
        )}
        <footer aria-live="polite">
          {layout.length} of {data?.total} nodes · {edges.length} links{" "}
          <span>━ Confirmed　┄ Inferred / unresolved</span>
          {data?.partial && "Partial view"}
          {offset > 0 && (
            <button onClick={() => skip(offset - 60)}>Previous</button>
          )}
          {!focus && data && data.total > offset + 60 && (
            <button onClick={() => skip(offset + 60)}>Next</button>
          )}
        </footer>
      </section>
      {selected && <Inspector item={selected} base={base} />}
    </div>
  );
}
