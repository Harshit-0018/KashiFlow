import React, { useState, useEffect } from "react";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Download,
  Eye,
  X,
} from "lucide-react";
import { Heading, useData } from "./common.jsx";
import { get, save, portable, incidentText, download } from "./data.mjs";

function Outcome({ at, name }) {
  const [out, loading] = useData("outcome", at);
  useEffect(() => {
    if (out)
      document.querySelector(".outcome")?.scrollIntoView({ block: "nearest" });
  }, [out]);
  if (!out) return loading;
  return (
    <section className="card pad outcome">
      <div className="row spread">
        <h2>Next 15 minutes</h2>
        <b className="badge">{out.result}</b>
      </div>
      <table>
        <thead>
          <tr>
            <th>Approach</th>
            {out.frames.map((f) => (
              <th key={f.at}>{f.at}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.keys(out.labels).map((id) => (
            <tr key={id}>
              <td>{name(id)}</td>
              {out.frames.map((f) => {
                const o = f.observations[id];
                return (
                  <td key={f.at} className={o.queue ? "queued" : ""}>
                    {o.access === "restricted"
                      ? "Closed"
                      : o.queue
                        ? "Queue"
                        : "Clear"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        {out.missed.length
          ? "Other qualifying queues in this window · " +
            out.missed.map(name).join(", ") +
            ". "
          : ""}
        Two consecutive queue readings at an initially clear marker qualify when
        all readings are open and known. Each replay covers one window.
      </p>
    </section>
  );
}

function Form({ decision, frame, previous, onSave, places }) {
  const [verdict, vote] = useState(""),
    [note, edit] = useState(""),
    [busy, saving] = useState(false),
    [error, fail] = useState("");
  async function submit(e) {
    e.preventDefault();
    saving(true);
    fail("");
    try {
      onSave(
        await save({
          decision_id: decision.decision_id,
          verdict,
          note: note.trim(),
        }),
      );
    } catch (e) {
      fail(e.message);
    } finally {
      saving(false);
    }
  }
  async function report() {
    try {
      const outcome = await get("outcome", decision.at);
      download(
        "KashiFlow-" + decision.decision_id + ".txt",
        incidentText({
          decision,
          replay: frame,
          outcome,
          review: previous,
          places,
        }),
      );
    } catch {
      fail("Unable to export. Check the connection to the local server.");
    }
  }
  return (
    <section className="card pad review">
      <h2>{previous ? "Review recorded" : "Your review"}</h2>
      {previous ? (
        <>
          <p>
            <b className="verdict">{previous.verdict}</b> ·{" "}
            {new Date(previous.recorded_at).toLocaleString()}
          </p>
          {previous.note && <blockquote>{previous.note}</blockquote>}
          <button className="btn primary" onClick={report}>
            <Download />
            Incident summary
          </button>
          {!portable && (
            <a
              className="small-link"
              href={"/api/reviews/" + previous.decision_id + "/export"}
              download
            >
              Export full JSON
            </a>
          )}
        </>
      ) : (
        <form onSubmit={submit}>
          <p>Would you follow this recommendation?</p>
          <div className="choices">
            {[
              [Check, "accept"],
              [X, "dismiss"],
              [CircleHelp, "unverifiable"],
            ].map(([Icon, v]) => (
              <button
                type="button"
                key={v}
                aria-pressed={v === verdict}
                onClick={() => vote(v)}
              >
                <Icon />
                {v}
              </button>
            ))}
          </div>
          <label>
            Reason <small>Optional · no personal details</small>
            <textarea
              value={note}
              onChange={(e) => edit(e.target.value)}
              maxLength={280}
              placeholder="What influenced your decision?"
            />
          </label>
          <button className="btn primary" disabled={!verdict || busy}>
            {busy ? "Recording…" : "Record review"}
          </button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      <p>
        {portable
          ? "Preview reviews last until reload. Export before closing."
          : "Reviews are final and saved in local SQLite. They never change the model."}
      </p>
    </section>
  );
}
export default function Review({ data, reviews, setReviews }) {
  const [idx, set] = useState(0),
    [open, reveal] = useState(false);
  const at = data.times[idx],
    name = (id) => data.places[id].name;
  const [frame, waitFrame] = useData("replay", at),
    [decision, waitDecision] = useData("watch", at);
  const go = (i) => {
    set(i);
    reveal(false);
    window.scrollTo(0, 0);
  };
  if (!frame || !decision) return !decision ? waitDecision : waitFrame;
  const previous = reviews.find((r) => r.decision_id === decision.decision_id);
  const { pick, ranking, threshold } = decision;
  return (
    <>
      <Heading
        title="Incident replay"
        sub="Simulated evening"
        tag="One review slot"
      >
        <div className="row clock-controls">
          <button
            className="btn"
            aria-label="Previous decision"
            disabled={!idx}
            onClick={() => go(idx - 1)}
          >
            <ChevronLeft />
          </button>
          <select
            aria-label="Decision time"
            value={idx}
            onChange={(e) => go(+e.target.value)}
          >
            {data.times.map((t, i) => (
              <option key={t} value={i}>
                {t} IST
              </option>
            ))}
          </select>
          <button
            className="btn"
            aria-label="Next decision"
            disabled={idx === data.times.length - 1}
            onClick={() => go(idx + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      </Heading>
      <div className="main-grid reviewgrid">
        <div className="side">
          <section className="card pad">
            <div className="eyebrow">First check · {at} IST</div>
            <div className="hero-choice">
              {pick ? name(pick) : "Hold the alert"}
            </div>
            <p>
              {pick
                ? "Highest eligible priority at or above the " +
                  threshold +
                  "-point threshold."
                : decision.abstention + "."}{" "}
              Scores are illustrative, separate from the historical forecasts.
            </p>
            <div className="signals">
              {frame.reports.length ? (
                frame.reports.map((r) => (
                  <span key={r.site}>
                    {name(r.site)} · {r.title} ·{" "}
                    {r.age === 0 ? "Just in" : r.age + " min old"} · expires in{" "}
                    {r.expires_in} min
                  </span>
                ))
              ) : (
                <span>No active reports</span>
              )}
            </div>
            {ranking.map((r) => (
              <div className="candidate" key={r.site}>
                <div className="row spread">
                  <strong>{name(r.site)}</strong>
                  {r.excluded ? (
                    <small>{r.excluded}</small>
                  ) : (
                    <b>{r.score.toFixed(1)} pts</b>
                  )}
                </div>
                <div className="track">
                  <i
                    className={
                      r.excluded ? "inactive" : r.site === pick ? "chosen" : ""
                    }
                    style={{ width: Math.min(100, r.score) + "%" }}
                  />
                </div>
                <small>
                  {r.base} base{" "}
                  {r.effects
                    .map(
                      (e) =>
                        "+ " + e.lift.toFixed(1) + " " + e.reason.toLowerCase(),
                    )
                    .join(" ")}
                </small>
              </div>
            ))}
            <p>
              Report effects halve every 15 minutes and expire. A selected road
              enters a 15-minute cooldown, including when you skip ahead.
            </p>
            <button
              className="btn"
              aria-expanded={open}
              onClick={() => reveal(!open)}
            >
              <Eye />
              {open ? "Hide outcome" : "Reveal next 15 minutes"}
            </button>
          </section>
          {open && <Outcome at={at} name={name} />}
        </div>
        <div className="side">
          <Form
            key={at}
            {...{ decision, frame, previous }}
            places={data.places}
            onSave={(r) => {
              setReviews([r, ...reviews]);
              reveal(true);
            }}
          />
          <section className="card pad">
            <h2>
              Review history{" "}
              <small>
                · {reviews.length} of {data.times.length}
              </small>
            </h2>
            {!reviews.length ? (
              <p>
                Record a decision to save it here. Try 18:00 and 18:20 to
                compare outcomes.
              </p>
            ) : (
              reviews.map((r) => {
                const t = "18:" + r.decision_id.slice(-2);
                return (
                  <button
                    className="history"
                    key={t}
                    onClick={() => go(data.times.indexOf(t))}
                  >
                    <b>{t} IST</b>
                    <span>{r.verdict}</span>
                    <ChevronRight />
                  </button>
                );
              })
            )}
          </section>
        </div>
      </div>
    </>
  );
}
