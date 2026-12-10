// Hash routes to pages. Light and dark follow the reader's setting, the ?theme= in the URL, or Credible's frame
// (publisher:color-scheme), in that order of precedence from last to first.
import { render } from "preact";
import { useEffect } from "preact/hooks";
import "./styles.css";
import { useRoute } from "./route";
import { setToday, toDate, today } from "./format";
import { query } from "./api";
import { Masthead, Footer, type Page } from "./ui";
import { BoardPage } from "./pages/board";
import { QuestionPage } from "./pages/question";
import { TrustPage } from "./pages/trust";
import { FedPage } from "./pages/fed";
import { BusinessPage } from "./pages/business";
import { StrangePage } from "./pages/strange";
import { AboutPage } from "./pages/about";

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
  useEffect(() => { window.scrollTo(0, 0); }, [r.parts.join("/")]);
  const [p0, p1] = r.parts;
  let body;
  let cur: Page = "";
  if (p0 === "q") { body = <QuestionPage id={p1} params={r.params} />; cur = "question"; }
  else if (p0 === "trust") { body = <TrustPage params={r.params} />; cur = "trust"; }
  else if (p0 === "fed") { body = <FedPage params={r.params} />; cur = "fed"; }
  else if (p0 === "business") { body = <BusinessPage params={r.params} />; cur = "business"; }
  else if (p0 === "strange") { body = <StrangePage />; cur = "strange"; }
  else if (p0 === "about") { body = <AboutPage />; cur = "about"; }
  else { body = <BoardPage params={r.params} />; cur = "board"; }
  return (
    <div class="page" data-route={r.parts.join("/")}>
      <Masthead current={cur} />
      <main>{body}</main>
      <Footer />
    </div>
  );
}

// "today" is the newest timestamp in the data (pm_meta): one small query before the first render (the clock if it fails)
query("meta").then((rows) => {
  const ts = rows.map((r) => toDate(r.data_through_ts)).filter((d): d is Date => !!d);
  if (ts.length) setToday(new Date(Math.max(...ts.map(Number))));
}, () => {}).finally(() => {
  (window.__pm as any).today = today().toISOString();
  render(<App />, document.getElementById("app")!);
});
