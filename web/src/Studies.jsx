import React, { useState } from "react";
import {
  AlarmClock,
  ArrowLeftRight,
  ChartSpline,
  Clock3,
  Download,
  FlaskConical,
  Route,
  Target,
  Timer,
} from "lucide-react";
import { Heading, Stat, Lines, useData } from "./common.jsx";
import { pct, clock, fmt, nearest, worst, download } from "./data.mjs";
function Slider({ title, index, max, select }) {
  return (
    <input
      type="range"
      aria-label={title}
      min="0"
      max={max}
      value={index}
      onChange={(e) => select(+e.target.value)}
      style={{ "--pos": (100 * index) / Math.max(1, max) + "%" }}
    />
  );
}
const labels = {
  hour: "Hour of day",
  ridge: "Ridge",
  xgboost: "XGBoost",
  logistic: "Logistic regression",
  persistence: "Last interval",
};
export function Forecast({ data }) {
  const [day, setDay] = useState(data.dates[0]),
    [slot, setSlot] = useState(72);
  const [rows, loading] = useData("forecast", day);
  const report = data.forecast;
  if (!rows) return loading;
  const index = nearest(rows, slot),
    [q, a, p, b, n, l, x] = rows[index],
    select = (i) => setSlot(rows[i][0]);
  const date = (d) =>
    new Date(d + "T12:00:00").toLocaleDateString("en-GB", {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  const exportDay = () =>
    download(
      "KashiFlow-" + day + ".csv",
      [
        "time_IST,archive_pct,ridge_pct,baseline_pct,queries,logistic_probability,xgb_probability",
        ...rows.map(([t, ...r]) => [clock(t), ...r].join(",")),
      ].join("\n"),
      "text/csv",
    );
  return (
    <>
      <Heading
        title="Forecast replay"
        sub="Citywide · 15-minute intervals"
        tag="2019 holdout"
      >
        <div className="row">
          <select
            aria-label="Test day"
            value={day}
            onChange={(e) => setDay(e.target.value)}
          >
            {data.dates.map((d) => (
              <option key={d} value={d}>
                {date(d)}
              </option>
            ))}
          </select>
          <button aria-label="Export day" className="btn" onClick={exportDay}>
            <Download />
          </button>
        </div>
      </Heading>
      <div className="stats">
        <Stat
          icon={ChartSpline}
          label="Ridge forecast"
          value={pct(p)}
          caption={"Extra time at " + clock(q) + " IST"}
        />
        <Stat
          icon={Timer}
          label="Archive estimate"
          value={pct(a)}
          caption={n + " sampled route queries"}
          color="orange"
        />
        <Stat
          icon={Target}
          label="Absolute error"
          value={Math.abs(p - a).toFixed(1)}
          unit="pp"
          caption="Percentage points of extra time"
          color="blue"
        />
      </div>
      <div className="main-grid">
        <section className="card study">
          <div className="cardhead">
            <h2>Predicted vs archived</h2>
            <button className="small-link" onClick={() => select(worst(rows))}>
              Biggest miss <Target />
            </button>
          </div>
          <div className="chartcaption warm">
            <i />
            Archive
            <i />
            Ridge forecast
            <span className="band" />
            90% band
          </div>
          <Lines
            rows={rows}
            index={index}
            select={select}
            maxX={96}
            ticks={[0, 16, 32, 48, 64, 80, 96]}
            label={clock}
            band={report.interval90.half_width_pp}
            mid
            aria="Archive and predicted travel-time premium"
          />
          <Slider
            title="Replay interval"
            index={index}
            max={rows.length - 1}
            select={select}
          />
          <div className="readout">
            <span className="time">
              <Clock3 />
              {clock(q)} IST
            </span>
            <span>
              Hourly baseline <b>{pct(b)}</b>
            </span>
          </div>
          <p>
            Choose an interval to compare the forecast with the archive. Gaps
            indicate missing intervals or missing recent history. The band
            covered {(report.interval90.test_coverage * 100).toFixed(1)}% of the
            test intervals.
          </p>
        </section>
        <div className="side">
          <section className="card pad">
            <h2>Model comparison</h2>
            <p>
              Mean absolute error across {fmt(report.blocks.test.windows)}{" "}
              intervals on {report.blocks.test.days} held-out dates. Lower is
              better.
            </p>
            {Object.entries(report.test)
              .sort((a, b) => a[1].mae - b[1].mae)
              .map(([k, v]) => (
                <div key={k} className="metric">
                  <span>{labels[k]}</span>
                  <div>
                    <i
                      style={{
                        width: (v.mae / 6) * 100 + "%",
                        background: k === "ridge" ? "#087e6a" : "#b5d3cd",
                      }}
                    />
                  </div>
                  <b>{v.mae.toFixed(2)}</b>
                </div>
              ))}
          </section>
          <section className="card pad">
            <h2>High-delay probability</h2>
            <p>
              Estimated chance of at least 30% extra travel time at {clock(q)}.
            </p>
            <div className="pills">
              <span>
                Logistic <b>{pct(l * 100, 1).replace("+", "")}</b>
              </span>
              <span>
                XGBoost <b>{pct(x * 100, 1).replace("+", "")}</b>
              </span>
            </div>
          </section>
        </div>
      </div>
      <p className="footnote">
        Each model uses completed intervals. Route samples vary over time. These
        estimates describe citywide journey times. Junction queue warnings
        require field observations.
      </p>
    </>
  );
}
export function Cascade() {
  const [study, loading] = useData("cascade"),
    [days, setDays] = useState("365"),
    [mode, setMode] = useState("linked"),
    [reverse, swap] = useState(false),
    [age, setAge] = useState(15);
  if (!study) return loading;
  const m = study.cases[days + "-" + mode],
    i = reverse ? 1 : 0,
    fit = m.source_to_target[i][1 - i],
    truth = reverse ? 0 : m.injected_weight;
  const effect = (weight, half, t) =>
    ((60 * weight * Math.log(2)) / half) * 2 ** (-t / half);
  const rows = Array.from({ length: 91 }, (_, t) => [
    t,
    effect(fit, m.half_life_minutes, t),
    effect(truth, 15, t),
  ]);
  const gain = (v) => (v > 0 ? "+" : "") + v.toFixed(3);
  return (
    <>
      <Heading
        title="Cascade lab"
        sub="Synthetic experiment"
        tag="Hawkes model"
      >
        <div className="row">
          <select
            value={mode}
            aria-label="Scenario"
            onChange={(e) => setMode(e.target.value)}
          >
            <option value="linked">Linked roads</option>
            <option value="independent">Shared rush hour only</option>
          </select>
          <select
            value={days}
            aria-label="Study length"
            onChange={(e) => setDays(e.target.value)}
          >
            <option value="365">365 days</option>
            <option value="120">120 days</option>
          </select>
        </div>
      </Heading>
      <div className="stats">
        <Stat
          icon={Route}
          label="Fitted weight"
          value={fit.toFixed(3)}
          caption={"Planted weight · " + truth.toFixed(3)}
        />
        <Stat
          icon={AlarmClock}
          label="Model half-life"
          color="orange"
          value={m.half_life_minutes}
          unit="min"
          caption={
            truth
              ? "Planted half-life · 15 min"
              : "No effect planted in this direction"
          }
        />
        <Stat
          icon={FlaskConical}
          label="Simulated test onsets"
          color="blue"
          value={fmt(m.test_events)}
          caption={m.dates[2] + " held-out days"}
        />
      </div>
      <div className="main-grid">
        <section className="card study">
          <div className="cardhead">
            <h2>Directional influence</h2>
            <button className="small-link" onClick={() => swap(!reverse)}>
              <ArrowLeftRight /> Swap
            </button>
          </div>
          <div className="flow" aria-label="Illustrative fitted influence">
            <b>{reverse ? "Godowlia" : "Girjaghar"}</b>
            <div style={{ "--strength": Math.min(1, rows[age][1] / 1.3) }}>
              <i />
              <span>›</span>
            </div>
            <b>{reverse ? "Girjaghar" : "Godowlia"}</b>
          </div>
          <div className="chartcaption warm">
            <i />
            Fitted rate
            <i />
            Planted rate
          </div>
          <Lines
            rows={rows}
            index={age}
            select={setAge}
            maxX={90}
            ticks={[0, 15, 30, 45, 60, 75, 90]}
            label={(v) => v + "m"}
            unit=""
            mid
            aria="Additional events per hour following one onset"
          />
          <Slider
            title="Minutes after onset"
            index={age}
            max={90}
            select={setAge}
          />
          <div className="readout">
            <span className="time">
              <Clock3 />
              {age} min later
            </span>
            <b>{rows[age][1].toFixed(3)} extra events/hour</b>
          </div>
          <p>
            The line fades with the fitted influence of a single onset. A
            near-zero rate means there is little evidence of a follow-on effect.
            Weight estimates direct follow-on events per onset.
          </p>
        </section>
        <div className="side">
          <section className="card pad">
            <h2>
              {m.stable_gain ? "Gain in this simulation" : "No reliable gain"}
            </h2>
            <p>
              Daily log-likelihood gain of the full network. Both 95% intervals
              must stay above zero.
            </p>
            {Object.entries(m.comparison).map(([k, v]) => (
              <div className="gain" key={k}>
                <b>{k === "seasonal" ? "Hourly pattern" : "Same road only"}</b>
                <strong>{gain(v.mean_daily_gain)}</strong>
                <small>95% interval · {v.ci95.map(gain).join(" to ")}</small>
              </div>
            ))}
          </section>
          <section className="card pad">
            <h2>What changed?</h2>
            <p>
              Both roads share a rush hour.{" "}
              {mode === "linked"
                ? "The simulation adds follow-on events from Girjaghar to Godowlia."
                : "No cross-road effect was added."}{" "}
              Swapping the direction changes the chart. The test still covers
              the full network.
            </p>
          </section>
        </div>
      </div>
      <p className="footnote">
        These scenarios use fictional event times. No field evidence of a link
        between these junctions is available yet.
      </p>
    </>
  );
}
