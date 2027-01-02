export const portable = Boolean(globalThis.KASHI_DEMO);
const reviews = [];
export async function get(name, key) {
  if (portable) {
    if (name === "reviews") return [...reviews];
    const dataset = globalThis.KASHI_DEMO[name];
    return key ? dataset[key] : dataset;
  }
  const suffix = key
    ? "?" +
      (name === "forecast" ? "date" : "at") +
      "=" +
      encodeURIComponent(key)
    : "";
  const response = await fetch("/api/" + name + suffix);
  if (!response.ok) throw Error("Could not load the selected record.");
  return response.json();
}
export async function save(item) {
  if (portable) {
    if (reviews.some((r) => r.decision_id === item.decision_id))
      throw Error("Already reviewed.");
    const saved = { ...item, recorded_at: new Date().toISOString() };
    reviews.unshift(saved);
    return saved;
  }
  const response = await fetch("/api/reviews", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(item),
  });
  if (!response.ok)
    throw Error(
      response.status === 409
        ? "Already reviewed. Reload to see the saved verdict."
        : "Could not save the review.",
    );
  return response.json();
}
export function download(name, text, type = "text/plain") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
export const fmt = (n) => n.toLocaleString("en-IN");
export const pct = (n, d = 1) => (n > 0 ? "+" : "") + n.toFixed(d) + "%";
export const clock = (q) =>
  String(Math.floor(q / 4)).padStart(2, "0") +
  ":" +
  String((q % 4) * 15).padStart(2, "0");
export const tone = (n) => (n >= 40 ? "coral" : n >= 20 ? "amber" : "teal");
export const hourLabel = (h) => clock(h * 4);
export const worst = (rows) =>
  rows.reduce(
    (best, row, i) =>
      Math.abs(row[1] - row[2]) > Math.abs(rows[best][1] - rows[best][2])
        ? i
        : best,
    0,
  );
export const nearest = (rows, slot) =>
  rows.reduce(
    (best, r, i) =>
      Math.abs(r[0] - slot) < Math.abs(rows[best][0] - slot) ? i : best,
    0,
  );
export function segments(rows) {
  const groups = [];
  for (const r of rows) {
    if (!groups.length || groups.at(-1).at(-1)[0] + 1 !== r[0]) groups.push([]);
    groups.at(-1).push(r);
  }
  return groups;
}
export function incidentText({ review, decision, replay, outcome, places }) {
  const name = (s) => places[s].name;
  const pick = decision.pick ? name(decision.pick) : decision.abstention;
  return (
    [
      "KashiFlow | Simulated incident review",
      decision.at + " IST   ·   " + decision.decision_id,
      "First check: " + pick,
      "Reviewer: " + review.verdict + " at " + review.recorded_at,
      "Notes: " + (review.note || "None"),
      "Reports: " +
        (replay.reports
          .map((e) => e.title + " (" + e.age + " min old)")
          .join(", ") || "None"),
      "Priority scores (illustrative):",
      ...decision.ranking.map(
        (r) =>
          name(r.site) +
          "   " +
          r.score +
          (r.excluded ? "   " + r.excluded : ""),
      ),
      "15-minute outcome: " + outcome.result,
      "Other qualifying queues: " +
        (outcome.missed.map(name).join(", ") || "None"),
      "Simulated decisions only. No field observations or live data.",
    ].join("\n") + "\n"
  );
}
