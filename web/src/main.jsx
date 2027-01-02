import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Map,
  ChartNoAxesCombined,
  Workflow,
  ClipboardCheck,
  BookOpen,
  X,
  Database,
} from "lucide-react";
import "leaflet/dist/leaflet.css";
import "./style.css";
import { useData } from "./common.jsx";
import Network from "./Network.jsx";
import { Forecast, Cascade } from "./Studies.jsx";
import Review from "./Review.jsx";
import { portable } from "./data.mjs";
const pages = {
  network: ["Network", Map],
  forecast: ["Forecasts", ChartNoAxesCombined],
  cascade: ["Cascade lab", Workflow],
  reviews: ["Incident replay", ClipboardCheck],
};
const page = () =>
  Object.hasOwn(pages, location.hash.slice(1))
    ? location.hash.slice(1)
    : "network";
function Guide({ close }) {
  const ref = useRef();
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onClose={close}
      onClick={(e) => {
        if (e.target === ref.current) ref.current.close();
      }}
    >
      <section className="pad">
        <div className="row spread">
          <h2>Data guide</h2>
          <button aria-label="Close guide" onClick={() => ref.current.close()}>
            <X />
          </button>
        </div>
        <h3>Historical network</h3>
        <p>
          137,592 route estimates across 143 observed dates from June to
          November 2019. The hour slider pools all dates in Indian Standard
          Time. Extra time compares summed traffic duration with the no-traffic
          estimate. A +30% reading means 13 minutes for a reference journey of
          10 minutes. Speeds use total distance divided by traffic time.
        </p>
        <p>
          Four road areas are ranked by extra time. Parking and riverfront
          anchors provide context. Each area includes routes with an endpoint
          within 500 m. Samples overlap. The color bands are descriptive. The
          2027 street snapshot and schematic river provide orientation only.
        </p>
        <h3>Forecasts and simulations</h3>
        <p>
          Ridge uses completed quarters to forecast citywide extra time on 29
          test dates. Cascade lab uses simulated events. Incident replay uses a
          fixed illustrative scoring rule and fictional observations. No live
          traffic or verified queue predictions are shown.
        </p>
        <h3>{portable ? "Portable preview" : "Local FastAPI session"}</h3>
        <p>
          {portable
            ? "Reviews are kept in this page until reload. Download the summary to keep a copy."
            : "Reviews stay in the local database. Only the first verdict is saved for each decision."}{" "}
          The dashboard makes no external data requests.
        </p>
        <h3>Sources</h3>
        <p>
          <a
            href="https://doi.org/10.5281/zenodo.10499064"
            target="_blank"
            rel="noreferrer"
          >
            Akbar et al. · CC BY 4.0
          </a>{" "}
          · Varanasi subset aggregated by KashiFlow.
          <br />
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noreferrer"
          >
            © OpenStreetMap contributors · ODbL
          </a>
          <br />
          <a
            href="https://github.com/Harshit-0018/KashiFlow"
            target="_blank"
            rel="noreferrer"
          >
            Harshit Singh · Project on GitHub
          </a>
        </p>
      </section>
    </dialog>
  );
}
function App() {
  const [data, loading] = useData("overview"),
    [history, wait] = useData("reviews");
  const [view, navigate] = useState(page),
    [show, setShow] = useState(false),
    [hour, setHour] = useState(18),
    [active, select] = useState("gir"),
    [saved, setReviews] = useState(null);
  useEffect(() => {
    const change = () => {
      navigate(page());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.title = pages[view][0] + " · KashiFlow";
  }, [view]);
  return (
    <>
      <header>
        <div className="bar">
          <a className="brand" href="#network" aria-label="KashiFlow home">
            <svg viewBox="0 0 40 40">
              <rect width="40" height="40" rx="12" fill="#086353" />
              <path
                stroke="#fff"
                d="M7 14C16 4 24 24 33 14M7 21C16 11 24 31 33 21M7 28C16 18 24 38 33 28"
                strokeWidth="2.8"
                strokeLinecap="round"
                fill="none"
              />
              <circle cx="27" cy="9.5" r="3" fill="#ffbc66" />
            </svg>
            Kashi<span>Flow</span>
          </a>
          <nav>
            {Object.entries(pages).map(([key, [title, Icon]]) => (
              <a
                href={"#" + key}
                key={key}
                aria-current={view === key ? "page" : undefined}
              >
                <Icon />
                {title}
              </a>
            ))}
          </nav>
          <button className="guide" onClick={() => setShow(true)}>
            <BookOpen />
            Data guide
          </button>
        </div>
      </header>
      <main>
        {!data ? (
          loading
        ) : view === "network" ? (
          <Network
            {...{ data, hour, setHour, active, select }}
            guide={() => setShow(true)}
          />
        ) : view === "forecast" ? (
          <Forecast data={data} />
        ) : view === "cascade" ? (
          <Cascade />
        ) : !history ? (
          wait
        ) : (
          <Review
            data={data}
            reviews={saved || history}
            setReviews={setReviews}
          />
        )}
      </main>
      <footer>
        <span>
          <Database />
          {portable ? "Portable preview" : "Local API"} · Live traffic off
        </span>
        <span>
          Self project by{" "}
          <a
            href="https://github.com/Harshit-0018/KashiFlow"
            target="_blank"
            rel="noreferrer"
          >
            Harshit Singh
          </a>
        </span>
      </footer>
      {show && <Guide close={() => setShow(false)} />}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
