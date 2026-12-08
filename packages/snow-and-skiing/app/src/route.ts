// Hash routing with all state in the URL (brief 8.2): page, story, country, region, period, press, view options,
// the open info panel and the theme. Back works, deep links work, a reload restores the view.
import { useEffect, useState } from "preact/hooks";

export type Route = { parts: string[]; params: Record<string, string> };

export function parse(hash = location.hash): Route {
  const h = hash.replace(/^#\/?/, "");
  const [path, qs = ""] = h.split("?");
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  const params: Record<string, string> = {};
  for (const [k, v] of new URLSearchParams(qs)) params[k] = v;
  return { parts: parts.length ? parts : ["today"], params };
}

export function href(parts: string[], params: Record<string, string | undefined | null> = {}): string {
  const keep: Record<string, string> = {};
  const cur = parse();
  if (cur.params.theme) keep.theme = cur.params.theme; // the reader's theme choice travels with every link
  for (const [k, v] of Object.entries(params)) if (v != null && v !== "") keep[k] = v;
  const qs = new URLSearchParams(keep).toString();
  return "#/" + parts.map(encodeURIComponent).join("/") + (qs ? "?" + qs : "");
}

/** Change view options on the current page (adds a history entry so Back undoes it). */
export function setParams(patch: Record<string, string | null | undefined>, replace = false) {
  const cur = parse();
  const next = { ...cur.params };
  for (const [k, v] of Object.entries(patch)) {
    if (v == null || v === "") delete next[k];
    else next[k] = v;
  }
  const qs = new URLSearchParams(next).toString();
  const h = "#/" + cur.parts.map(encodeURIComponent).join("/") + (qs ? "?" + qs : "");
  if (replace) history.replaceState(null, "", h);
  else history.pushState(null, "", h);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}

export function useRoute(): Route {
  const [r, setR] = useState(parse());
  useEffect(() => {
    const on = () => {
      setR(parse());
      const t = parse().params.theme;
      if (t === "dark" || t === "light") document.documentElement.dataset.theme = t;
      else delete document.documentElement.dataset.theme;
    };
    window.addEventListener("hashchange", on);
    window.addEventListener("popstate", on);
    return () => {
      window.removeEventListener("hashchange", on);
      window.removeEventListener("popstate", on);
    };
  }, []);
  return r;
}
