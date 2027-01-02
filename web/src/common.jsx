import React, { useEffect, useId, useRef, useState } from "react";
import { Download, MapPin, History } from "lucide-react";
import { get, segments, nearest } from "./data.mjs";
export function useData(name, key) {
  const [value, set] = useState({}),
    [tryCount, retry] = useState(0);
  useEffect(() => {
    let current = true;
    get(name, key)
      .then((data) => {
        if (current) set({ key, data });
      })
      .catch(() => {
        if (current) set({ key, error: true });
      });
    return () => {
      current = false;
    };
  }, [name, key, tryCount]);
  return [
    value.key === key ? value.data : null,
    value.error ? (
      <div className="notice">
        Unable to load data.{" "}
        <button onClick={() => retry((n) => n + 1)}>Retry</button>
      </div>
    ) : (
      <div className="notice" role="status">
        Loading…
      </div>
    ),
  ];
}
export function Heading({ title, sub, tag, action, children }) {
  return (
    <div className="heading">
      <div>
        <h1>{title}</h1>
        <div className="subtitle">
          {sub === "Varanasi, Uttar Pradesh" ? <MapPin /> : <History />}
          {sub}
          <span className="sep" /> <span>{tag}</span>
        </div>
      </div>
      {children || (
        <button className="btn" onClick={action}>
          <Download />
          Export data
        </button>
      )}
    </div>
  );
}
export function Stat({
  icon: Icon,
  label,
  value,
  unit,
  series,
  index,
  color = "green",
  caption,
}) {
  const id = useId();
  let points;
  if (series) {
    const lo = Math.min(...series),
      hi = Math.max(...series);
    points = series.map((v, i) => [
      (i / (series.length - 1)) * 108,
      38 - (32 * (v - lo)) / (hi - lo || 1),
    ]);
  }
  return (
    <section className={"card stat " + color}>
      <div>
        <div className="statlabel">
          <Icon />
          {label}
        </div>
        <strong>{value}</strong> {unit && <span>{unit}</span>}
        {caption && <small>{caption}</small>}
      </div>
      {points && (
        <svg aria-hidden viewBox="-5 0 118 44">
          <defs>
            <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="currentColor" stopOpacity=".25" />
              <stop offset="1" stopColor="currentColor" stopOpacity="0" />
            </linearGradient>
          </defs>
          <polygon
            fill={"url(#" + id + ")"}
            points={"0,44 " + points.join(" ") + " 108,44"}
          />
          <polyline
            points={points.join(" ")}
            stroke="currentColor"
            strokeWidth="2"
            strokeLinejoin="round"
            fill="none"
          />
          <circle
            cx={points[index][0]}
            cy={points[index][1]}
            r="4"
            fill="currentColor"
            stroke="white"
            strokeWidth="1.6"
          />
        </svg>
      )}
    </section>
  );
}
export function Lines({
  rows,
  index,
  select,
  maxX,
  ticks,
  label,
  aria,
  unit = "%",
  band,
  mid = false,
}) {
  const ref = useRef(null),
    [size, set] = useState([500, 200]);
  useEffect(() => {
    const o = new ResizeObserver(([e]) =>
      set([e.contentRect.width, e.contentRect.height]),
    );
    o.observe(ref.current);
    return () => o.disconnect();
  }, []);
  const [w, h] = size,
    left = unit ? 38 : 32,
    right = w - 21,
    current = rows[index];
  const bounds = rows.flatMap((r) => [
    r[1],
    r[2] - (band || 0),
    r[2] + (band || 0),
  ]);
  const gap = unit ? 10 : 0.5;
  const low = Math.floor(Math.min(0, ...bounds) / gap) * gap,
    high = Math.max(gap, Math.ceil(Math.max(...bounds) / gap) * gap);
  const X = (x) => left + ((right - left) * x) / maxX,
    Y = (y) => h - 26 - ((h - 42) * (y - low)) / (high - low);
  const step =
    gap * Math.max(1, Math.ceil((high - low) / gap / (h > 200 ? 6 : 3)));
  const horiz = [];
  for (let i = 0; i <= high; i += step) horiz.push(i);
  for (let i = -step; i >= low; i -= step) horiz.push(i);
  const pick = (e) => {
    const v =
      ((e.clientX - ref.current.getBoundingClientRect().x - left) /
        (right - left)) *
      maxX;
    select(nearest(rows, v));
  };
  const path = (chunk, k, d = 0) =>
    chunk.map((r) => X(r[0]) + "," + Y(r[k] + d)).join(" ");
  return (
    <svg
      className="chart"
      ref={ref}
      role="img"
      aria-label={aria}
      onClick={pick}
      onPointerMove={(e) => {
        if (e.buttons === 1) pick(e);
      }}
    >
      {horiz.map((y) => (
        <g key={y}>
          <line
            x1={left}
            x2={right}
            y1={Y(y)}
            y2={Y(y)}
            stroke="#e6ebe9"
            strokeDasharray={y ? "3 3" : ""}
          />
          <text x={left - 6} y={Y(y) + 4} textAnchor="end">
            {y}
            {unit}
          </text>
        </g>
      ))}
      {ticks
        .filter((_, i) => w > 425 || ticks.length <= 5 || i % 2 === 0)
        .map((x) => (
          <text x={X(x)} y={h - 4} key={x} textAnchor="middle">
            {label(x)}
          </text>
        ))}
      {segments(rows).map((chunk, i) => (
        <g key={i}>
          {band && (
            <polygon
              fill="#e5f1ed"
              points={
                path(chunk, 2, band) +
                " " +
                path([...chunk].reverse(), 2, -band)
              }
            />
          )}
          {[2, 1].map((k) => (
            <polyline
              key={k}
              points={path(chunk, k)}
              stroke={k === 1 ? "#087e6a" : mid ? "#dd8035" : "#95a3ae"}
              strokeWidth={k === 1 ? 2.6 : 2}
              strokeDasharray={k === 2 ? "5 4" : ""}
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          ))}
          {chunk.length === 1 &&
            [1, 2].map((k) => (
              <circle
                key={k}
                cx={X(chunk[0][0])}
                cy={Y(chunk[0][k])}
                r={2.5}
                fill={k === 1 ? "#087e6a" : "#dd8035"}
              />
            ))}
        </g>
      ))}
      <line
        x1={X(current[0])}
        x2={X(current[0])}
        y1="7"
        y2={h - 24}
        stroke="#69968d"
        strokeDasharray="3 3"
      />
      {[2, 1].map((k) => (
        <circle
          key={k}
          cx={X(current[0])}
          cy={Y(current[k])}
          r="4.7"
          stroke="white"
          strokeWidth="1.6"
          fill={k === 1 ? "#087e6a" : mid ? "#dd8035" : "#95a3ae"}
        />
      ))}
    </svg>
  );
}
