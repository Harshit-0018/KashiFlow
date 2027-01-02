import { build } from "esbuild";
import { readFileSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import process from "node:process";

process.chdir(fileURLToPath(new URL(".", import.meta.url)));
const read = (p) => readFileSync(p, "utf8");
const result = await build({
  entryPoints: ["src/main.jsx"],
  outfile: "dist/app.js",
  bundle: true,
  write: false,
  minify: true,
  jsx: "automatic",
  target: "es2022",
  define: { "process.env.NODE_ENV": '"production"' },
  loader: { ".woff2": "dataurl", ".png": "dataurl" },
  legalComments: "inline",
});
const licenses = [
  "react",
  "react-dom",
  "scheduler",
  "leaflet",
  "lucide-react",
  "@fontsource-variable/dm-sans",
]
  .map((p) => p + "\n" + read("node_modules/" + p + "/LICENSE"))
  .join("\n\n")
  .replace(/\r\n/g, "\n");
const js = result.outputFiles.find((f) => f.path.endsWith(".js")).text;
const css = result.outputFiles.find((f) => f.path.endsWith(".css")).text;
const data = execFileSync(
  process.env.PYTHON || "python",
  ["-m", "src.console"],
  { cwd: "..", encoding: "utf8" },
).trim();
const html = (style, script) =>
  '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#075b50"><title>KashiFlow · Varanasi traffic</title><link rel="icon" href="data:,">' +
  style +
  '</head><body><div id="root"></div>' +
  script +
  "</body></html>\n";
rmSync("dist", { recursive: true, force: true });
mkdirSync("dist");
writeFileSync("dist/app.js", js);
writeFileSync("dist/app.css", css);
writeFileSync("dist/licenses.txt", licenses);
writeFileSync(
  "dist/index.html",
  html(
    '<link rel="stylesheet" href="/app.css">',
    '<script src="/app.js"></script>',
  ),
);
const preview = html(
  "<style>" + css + "</style>",
  "<script>window.KASHI_DEMO=" +
    data.replaceAll("<", "\\u003c") +
    ";</script><script>" +
    js.replaceAll("</script", "<\\/script") +
    "</script><!--\n" +
    licenses.replaceAll("-->", "-- >") +
    "\n-->",
);
writeFileSync("../Dashboard.html", preview);
console.log(
  "Built local console and standalone Dashboard.html (" +
    Math.ceil(preview.length / 1024) +
    " KiB)",
);
