import { create } from "zustand";
import { useQuery } from "@tanstack/react-query";
export type Meta = {
  q?: string;
  language?: string;
  roles?: string[];
  frameworks?: string[];
  columns?: {
    name: string;
    type: string;
    foreign?: string;
    primary?: boolean;
  }[];
  method?: string;
  full?: string;
  framework?: string;
  handler?: string;
  table?: string;
  members?: number;
  declared?: string;
  resolved?: string;
  coverage?: string;
};
export type Item = {
  id: string;
  kind: string;
  name: string;
  path: string;
  line: number;
  end: number;
  status: string;
  meta: Meta;
  snippet?: string;
  source?: string;
  target?: string;
};
export type Graph = {
  nodes: Item[];
  edges: Item[];
  total: number;
  partial: boolean;
  paths: Record<string, string[]>;
};
type Counts = Record<string, number>;
type Summary = {
  revision: string | null;
  date: number;
  files: number;
  reused: number;
  nodes: number;
  edges: number;
  cycles: number;
  unresolved: number;
  seconds: number;
  frameworks: string[];
  coverage: Counts;
  kinds: Counts;
  languages: Counts;
  warnings: { path: string; message: string }[];
  changes: {
    unstaged: string[] | null;
    added: string[];
    modified: string[];
    removed: string[];
    nodes: Record<string, { name: string }[]>;
    edges: Record<string, { name: string }[]>;
  };
};
export type Repo = {
  name: string;
  id: string;
  kind: string;
  root: string;
  summary: Summary | null;
};
export type Job = {
  repo: string;
  id: string;
  state: string;
  done: number;
  total: number;
  error?: string;
  started: number;
  report?: { seconds: number; files: number; reused: number };
};
export type Submission = { repo: string; job: string };
export const terminal = [
  "completed",
  "warnings",
  "failed",
  "interrupted",
  "cancelled",
];
export const token =
  new URLSearchParams(location.hash.slice(1)).get("token") ||
  sessionStorage.getItem("stacklens") ||
  "";
if (token) {
  sessionStorage.setItem("stacklens", token);
  history.replaceState(null, "", location.pathname);
}
export async function api<T>(
  path: string,
  body?: unknown,
  method?: string,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    signal,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type":
        body instanceof File ? "application/zip" : "application/json",
    },
    method: method || (body === undefined ? "GET" : "POST"),
    body: body instanceof File ? body : JSON.stringify(body),
  });
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => null))?.error || response.statusText,
    );
  return response.json();
}
export const useData = <T>(
  path: string,
  enabled = true,
  refetchInterval: number | false = false,
) =>
  useQuery({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled,
    refetchInterval,
  });
type State = {
  page: string;
  selected?: Item;
  focus: string;
  go: (page: string, item?: Item, focus?: string) => void;
  select: (selected?: Item) => void;
};
export const useUI = create<State>((set) => ({
  page: "Overview",
  focus: "",
  go: (page, selected, focus = "") => set({ page, selected, focus }),
  select: (selected) => set({ selected }),
}));
export const enc = encodeURIComponent;
export function download(name: string, body: string, type = "text/plain") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
