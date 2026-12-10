// Difficulty in local colours. North America: green circle, blue square, black diamond; Europe: blue, red, black
// (green for beginner areas in some countries); Japan: green, red, black. The normalised name sits beside the colour.
import { fmt } from "./format";
import type { Row } from "./api";

export type Conv = "north_america" | "europe" | "japan";
export const DIFFS = ["novice", "easy", "intermediate", "advanced", "expert", "freeride"] as const;
export const DIFF_NAME: Record<string, string> = { novice: "Beginner", easy: "Easy", intermediate: "Intermediate", advanced: "Advanced", expert: "Expert", freeride: "Off-piste and ski routes", extreme: "Extreme", unrated: "Not rated" };
const LOCAL: Record<Conv, Record<string, [string, string]>> = {
  north_america: { novice: ["green", "Green circle"], easy: ["green", "Green circle"], intermediate: ["blue", "Blue square"], advanced: ["black", "Black diamond"], expert: ["black", "Double black"], freeride: ["orange", "Off-piste"] },
  europe: { novice: ["green", "Green"], easy: ["blue", "Blue"], intermediate: ["red", "Red"], advanced: ["black", "Black"], expert: ["black", "Black (expert)"], freeride: ["orange", "Ski route"] },
  japan: { novice: ["green", "Green (beginner)"], easy: ["green", "Green"], intermediate: ["red", "Red"], advanced: ["black", "Black"], expert: ["black", "Black (expert)"], freeride: ["orange", "Off-piste"] },
};
export const conv = (c: string | null | undefined): Conv => (c === "north_america" || c === "japan" ? c : "europe");
export const colourVar = (c: string | null | undefined) => (c ? `var(--${c === "orange" ? "orange" : c})` : "var(--ghost)");
export function local(convention: string | null | undefined, difficulty: string): { colour: string; name: string } {
  if (difficulty === "unrated") return { colour: "var(--ghost)", name: "Not rated" };
  const [c, n] = LOCAL[conv(convention)][difficulty] ?? ["ghost", DIFF_NAME[difficulty] ?? difficulty];
  return { colour: colourVar(c), name: n };
}
/** The shape a convention uses for a difficulty (only North America uses shapes). */
export function shape(convention: string | null | undefined, difficulty: string): "round" | "square" | "diamond" {
  if (conv(convention) !== "north_america") return "round";
  if (difficulty === "intermediate") return "square";
  if (difficulty === "advanced" || difficulty === "expert") return "diamond";
  return "round";
}
export const CONV_NAME: Record<Conv, string> = { north_america: "North America", europe: "Europe", japan: "Japan" };

/** Run km by difficulty for an area card, in local colours, easiest first. */
export function runParts(a: Row) {
  const parts = [...DIFFS, "unrated"].map((d) => {
    const v = a[`km_${d}`] ?? 0;
    const l = local(a.convention, d);
    return { key: d, name: `${l.name} (${DIFF_NAME[d].toLowerCase()})`, short: l.name, v, color: l.colour };
  });
  // merge North America's two green steps and Europe's expert into advanced's colour band, keeping the names
  return parts.filter((p) => p.v > 0.05);
}
export const LIFTS: [string, string][] = [["gondola", "Gondolas"], ["cable_car", "Cable cars"], ["chair", "Chairlifts"], ["surface", "Drag lifts"], ["carpet", "Magic carpets"], ["train", "Trains and funiculars"]];
export const LIFT_COLOR: Record<string, string> = { gondola: "var(--seq-6)", cable_car: "var(--seq-5)", chair: "var(--seq-4)", surface: "var(--seq-3)", carpet: "var(--seq-2)", train: "var(--ink-4)" };
export function placeLine(a: Row) {
  return [a.locality, a.admin_region, a.country_name ?? a.country].filter(Boolean).filter((v, i, arr) => arr.indexOf(v) === i).join(", ");
}
export const vert = (a: Row) => fmt.elev(a.vertical_m);

/** A station network's plain name. */
export const NET: Record<string, string> = {
  snotel: "SNOTEL snow pillow", ghcnd: "NOAA weather station", eccc: "Environment Canada station", bc_pillow: "BC snow pillow",
  canswe: "Canadian snow survey", meteoswiss: "MeteoSwiss station", slf: "SLF snow station", meteofrance: "Météo-France station",
  geosphere: "GeoSphere Austria station", snowgrid: "GeoSphere SNOWGRID model point", dwd: "German Weather Service station", jma: "Japan Meteorological Agency station",
};
export const netName = (s: string | null | undefined) => (s ? NET[s] ?? s : "");
