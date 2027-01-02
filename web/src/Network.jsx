import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Database,
  Expand,
  Gauge,
  Layers2,
  LocateFixed,
  Minus,
  Pause,
  Play,
  Plus,
  Shrink,
  Timer,
} from "lucide-react";
import { fmt, pct, tone, hourLabel, download } from "./data.mjs";
import { Heading, Stat, Lines } from "./common.jsx";

// Schematic river edge for orientation only. Road vertices come from the OSM snapshot.
const bank = [
  [25.35, 83.045],
  [25.33, 83.032],
  [25.322, 83.024],
  [25.317, 83.021],
  [25.314, 83.0174],
  [25.311, 83.014],
  [25.30715, 83.0107],
  [25.302, 83.0099],
  [25.297, 83.0107],
  [25.29, 83.012],
  [25.27, 83.022],
];
const position = (place) => [place.xy[1], place.xy[0]];
function Streets({ data, hour, active, select }) {
  const root = useRef(null),
    map = useRef(null),
    home = useRef(null);
  const [major, setMajor] = useState(false),
    [big, setBig] = useState(false);
  useEffect(() => {
    const m = L.map(root.current, {
      attributionControl: false,
      zoomControl: false,
      zoomSnap: 0.1,
      zoomDelta: 0.6,
      minZoom: 13,
      maxZoom: 18,
      scrollWheelZoom: false,
      preferCanvas: true,
      maxBounds: [
        [25.286, 82.977],
        [25.334, 83.034],
      ],
    });
    map.current = m;
    const places = Object.values(data.places).map(position);
    const center = () =>
      m.fitBounds(places, {
        paddingTopLeft: [62, 56],
        paddingBottomRight: [66, 56],
        animate: false,
      });
    home.current = center;
    const resize = new ResizeObserver(() => {
      m.invalidateSize();
      center();
    });
    resize.observe(root.current);
    center();
    const opt = { interactive: false };
    L.polygon(
      [...bank, ...[...bank].reverse().map(([y, x]) => [y, x + 0.0105])],
      {
        ...opt,
        color: "#aacfdc",
        fillColor: "#bfe0ec",
        fillOpacity: 1,
        weight: 1,
      },
    ).addTo(m);
    for (let i = 1; i < 4; i++)
      L.polyline(
        bank.map(([y, x]) => [y, x + i * 0.0026]),
        { ...opt, color: "#d5ebf2", weight: 1, opacity: 0.8 },
      ).addTo(m);
    const { nodes, ways } = data.streets;
    const roads = [[], []];
    const xy = nodes.map(([x, y]) => [25.3 + y / 1e7, 83 + x / 1e7]);
    for (const [, , kind, path] of ways)
      roads[kind].push(path.map((i) => xy[i]));
    const groups = [
      [0, "#dbdcd4", 3.8],
      [0, "#ffffff", 2.5],
      [1, "#d8c5a0", 6.5],
      [1, "#fff4d2", 4.8],
    ];
    for (const [id, color, weight] of groups) {
      if (major && !id) continue;
      L.polyline(roads[id], { ...opt, color, weight, smoothFactor: 0.3 }).addTo(
        m,
      );
    }
    const label = (p, text, cls) =>
      L.marker(p, {
        ...opt,
        keyboard: false,
        icon: L.divIcon({
          className: "map-label " + cls,
          iconSize: [112, 20],
          html: text,
        }),
      }).addTo(m);
    label([25.306, 83.016], "<span>Ganga</span>", "river");
    label([25.312, 82.997], "VARANASI", "city");
    L.control.scale({ imperial: false, maxWidth: 85 }).addTo(m);
    return () => {
      resize.disconnect();
      m.remove();
    };
  }, [data, major]);
  useEffect(() => {
    const layer = L.layerGroup().addTo(map.current);
    for (const [id, place] of Object.entries(data.places)) {
      const road = data.roads.includes(id),
        selected = active === id,
        value = data.analysis.sites[id][hour].excess;
      const side = ["gir", "ben", "son", "mai"].includes(id) ? "left" : "right";
      const text = id === "das" ? "Dashashwamedh" : place.name;
      const marker = L.marker(position(place), {
        title: place.name,
        zIndexOffset: selected ? 1000 : road ? 500 : 0,
        icon: L.divIcon({
          className:
            "map-pin " +
            id +
            " " +
            side +
            " " +
            (road ? tone(value) : "context") +
            (selected ? " selected" : ""),
          iconSize: [20, 20],
          html:
            "<i></i><span>" +
            text +
            (road ? "<b>" + pct(value) + "</b>" : "") +
            "</span>",
        }),
      }).addTo(layer);
      marker.getElement().setAttribute("aria-label", "Inspect " + place.name);
      marker.on("click", () => select(id));
    }
    return () => layer.remove();
  }, [data, major, hour, active, select]);
  useEffect(() => {
    const esc = (e) => {
      if (e.key === "Escape") setBig(false);
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, []);
  return (
    <div className={"mapbox" + (big ? " expanded" : "")}>
      <div className="map" ref={root} aria-label="Old city street network" />
      <div className="tools top">
        <button onClick={() => setMajor(!major)} aria-pressed={major}>
          <Layers2 size={15} />
          {major ? "Major roads" : "All roads"}
        </button>
        <button
          aria-label={big ? "Exit full map" : "Expand map"}
          onClick={() => setBig(!big)}
        >
          {big ? <Shrink /> : <Expand />}
        </button>
      </div>
      <div className="tools zoom">
        <button aria-label="Zoom in" onClick={() => map.current.zoomIn()}>
          <Plus />
        </button>
        <button aria-label="Zoom out" onClick={() => map.current.zoomOut()}>
          <Minus />
        </button>
        <button aria-label="Fit all locations" onClick={() => home.current()}>
          <LocateFixed />
        </button>
      </div>
      <small className="credit">
        <a
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer"
        >
          © OpenStreetMap
        </a>{" "}
        · River schematic
      </small>
    </div>
  );
}
export default function Network({
  data,
  hour,
  setHour,
  active,
  select,
  guide,
}) {
  const [play, setPlay] = useState(false);
  const { analysis: a, roads, places } = data,
    stat = a.hours[hour],
    local = a.sites[active][hour];
  const adjust = (h) => {
    setPlay(false);
    setHour((24 + h) % 24);
  };
  useEffect(() => {
    if (!play) return;
    const id = setInterval(() => setHour((h) => (h + 1) % 24), 1700);
    return () => clearInterval(id);
  }, [play, setHour]);
  const exportCSV = () =>
    download(
      "KashiFlow-hourly.csv",
      [
        "hour_ist,area,queries,estimated_kmh,extra_time_pct",
        ...a.hours.flatMap((v, h) =>
          ["city", ...Object.keys(places)].map((id) => {
            const s = id === "city" ? v : a.sites[id][h];
            return [
              hourLabel(h),
              id === "city" ? "Varanasi" : places[id].name,
              s.n,
              s.speed,
              s.excess,
            ].join(",");
          }),
        ),
      ].join("\n"),
      "text/csv",
    );
  return (
    <>
      <Heading
        title="Traffic overview"
        sub="Varanasi, Uttar Pradesh"
        tag="2019 archive"
        action={exportCSV}
      />
      <div className="stats">
        <Stat
          icon={Timer}
          label="Extra travel time"
          value={pct(stat.excess)}
          series={a.hours.map((s) => s.excess)}
          index={hour}
          color="orange"
        />
        <Stat
          icon={Gauge}
          label="Estimated speed"
          value={stat.speed.toFixed(1)}
          unit="km/h"
          series={a.hours.map((s) => s.speed)}
          index={hour}
        />
        <Stat
          icon={Database}
          label="Route queries"
          value={fmt(stat.n)}
          series={a.hours.map((s) => s.n)}
          index={hour}
          color="blue"
        />
      </div>
      <div className="main-grid">
        <section className="card mapcard">
          <div className="cardhead">
            <h2>Old city network</h2>
            <span className="time">
              <Clock3 />
              {hourLabel(hour)} IST
            </span>
          </div>
          <Streets {...{ data, hour, active, select }} />
          <div className="legend">
            <span>Extra time</span>
            <i className="teal" />
            Below 20%
            <i className="amber" />
            20–39%
            <i className="coral" />
            40%+
            <i className="context" />
            Context
          </div>
          <div className="timeline">
            <div className="transport">
              <button
                aria-label="Previous hour"
                onClick={() => adjust(hour - 1)}
              >
                <ChevronLeft />
              </button>
              <button
                className="play"
                aria-label={play ? "Pause playback" : "Play hours"}
                onClick={() => setPlay(!play)}
              >
                {play ? <Pause /> : <Play />}
              </button>
              <button aria-label="Next hour" onClick={() => adjust(hour + 1)}>
                <ChevronRight />
              </button>
            </div>
            <div className="scrub">
              <input
                aria-label="Hour of day"
                aria-valuetext={hourLabel(hour)}
                type="range"
                min="0"
                max="23"
                value={hour}
                onChange={(e) => adjust(+e.target.value)}
                style={{ "--pos": (hour / 23) * 100 + "%" }}
              />
              <div className="ticks">
                {[0, 6, 12, 18, 23].map((h) => (
                  <button key={h} onClick={() => adjust(h)}>
                    {hourLabel(h)}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>
        <div className="side">
          <section className="card ranking">
            <div className="cardhead">
              <h2>Junction ranking</h2>
              <button className="small-link" onClick={guide}>
                Method <ArrowUpRight />
              </button>
            </div>
            <div className="columns">
              <span>Approach</span>
              <span>Extra time</span>
            </div>
            {a.rankings[hour].map((id, i) => {
              const s = a.sites[id][hour];
              return (
                <button
                  className={"junction " + tone(s.excess)}
                  aria-pressed={active === id}
                  key={id}
                  onClick={() => select(id)}
                >
                  <em>0{i + 1}</em>
                  <span>{places[id].name}</span>
                  <b>{pct(s.excess)}</b>
                  <ChevronRight />
                </button>
              );
            })}
          </section>
          <section className="card detail">
            <div className="cardhead">
              <h2>{places[active].name}</h2>
              <span className="subtle">
                {roads.includes(active) ? "Approach" : "Context site"}
              </span>
            </div>
            <div className="pairs">
              <span>
                <b>{local.speed.toFixed(1)}</b> km/h
              </span>
              <span>
                <b>{local.n}</b> queries
              </span>
              <span>
                <b>{pct(local.excess)}</b> extra
              </span>
            </div>
            <div className="chartcaption">
              <i />
              Area <i />
              City average
            </div>
            <Lines
              rows={a.hours.map((s, h) => [
                h,
                a.sites[active][h].excess,
                s.excess,
              ])}
              select={adjust}
              index={hour}
              maxX={23}
              ticks={[0, 6, 12, 18, 23]}
              label={hourLabel}
              aria="Area and city extra time by hour"
            />
          </section>
        </div>
      </div>
      <p className="footnote">
        Citywide estimates pool {fmt(data.archive.unique_valid_queries)}{" "}
        historical route queries across {data.archive.days} dates. Site samples
        cover endpoints within 500 m and can overlap.
      </p>
    </>
  );
}
