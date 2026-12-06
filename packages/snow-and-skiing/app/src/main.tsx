// Snowline: hash routes to pages. Light and dark follow the reader's setting, the ?theme= in the URL, or Credible's
// frame (publisher:color-scheme), in that order of precedence from last to first.
import { render } from "preact";
import { useEffect } from "preact/hooks";
import "./styles.css";
import { useRoute } from "./route";
import { useUnits, setToday, toDate, today } from "./format";
import { query } from "./api";
import { Masthead, Footer, type Page } from "./ui";
import { TodayPage } from "./pages/today";
import { AreaPage } from "./pages/area";
import { SeasonPage } from "./pages/season";
import { WintersPage } from "./pages/winters";
import { MountainsPage } from "./pages/mountains";
import { RecordsPage } from "./pages/records";
import { AboutPage } from "./pages/about";
import { UsPage } from "./pages/us";
import { PlanPage } from "./pages/plan";

// Credible holds the frame light or dark and says so; answer once the page is drawn in that mode
window.addEventListener("message", (e) => {
  if (e.source !== window.parent || e.data?.type !== "publisher:color-scheme") return;
  const mode = e.data.mode === "dark" ? "dark" : "light";
  if (!/[?&]theme=/.test(location.hash)) document.documentElement.dataset.theme = mode;
  window.parent.postMessage({ type: "publisher:color-scheme-applied", mode }, e.origin);
});
if (window.parent !== window) window.parent.postMessage({ type: "publisher:color-scheme-request" }, "*");

function App() {
  const r = useRoute();
  // a change of units re-renders every page from the rows it already holds: no reload, no new query
  const units = useUnits();
  useEffect(() => { window.scrollTo(0, 0); }, [r.parts.join("/")]);
  const [p0, p1] = r.parts;
  let body;
  let cur: Page = "";
  if (p0 === "area" && p1) body = <AreaPage id={p1} params={r.params} />;
  else if (p0 === "season") { body = <SeasonPage params={r.params} />; cur = "season"; }
  else if (p0 === "winters") { body = <WintersPage params={r.params} />; cur = "winters"; }
  else if (p0 === "mountains") { body = <MountainsPage params={r.params} />; cur = "mountains"; }
  else if (p0 === "records") { body = <RecordsPage params={r.params} />; cur = "records"; }
  else if (p0 === "about") { body = <AboutPage />; cur = "about"; }
  else if (p0 === "us") { body = <UsPage params={r.params} />; cur = "us"; }
  else if (p0 === "plan") { body = <PlanPage params={r.params} />; cur = "plan"; }
  else { body = <TodayPage params={r.params} />; cur = "today"; }
  return (
    <div class="page" data-route={r.parts.join("/")}>
      <Masthead current={cur} units={units} />
      <main>{body}</main>
      <Footer />
    </div>
  );
}

// "today" is the newest reading in the data: one small query before the first render (the clock's date if it fails)
query("snow_meta").then((rows) => { if (rows[0]?.as_of) setToday(toDate(rows[0].as_of)); }, () => {}).finally(() => {
  // for the checks: the date the app took as today
  (window.__snow as any).today = today().toISOString().slice(0, 10);
  render(<App />, document.getElementById("app")!);
});
