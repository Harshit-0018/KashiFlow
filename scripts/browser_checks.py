"""Optional Playwright smoke tests for all five local HTML files."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def launch(p):
    return p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)


with sync_playwright() as p:
    b = launch(p)
    for width in (1320, 390):
        t = b.new_page(viewport={"width": width, "height": 950})
        errors = []
        t.on("pageerror", lambda e, log=errors: log.append(str(e)))
        t.goto(Path("KashiFlow.html").resolve().as_uri())
        for key, name in zip(
            ["parking", "restriction", "quiet", "evening"],
            ["Girjaghar", "Maidagin", "Girjaghar", "Godowlia"],
        ):
            t.select_option("#scenario", key)
            assert name in t.inner_text("#pick")
        t.locator("#age").press("End")
        assert "Girjaghar" in t.inner_text("#pick")
        assert not errors, errors
        assert t.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        assert t.evaluate(
            "Array.from(document.links).every(a=>!a.hash||!a.href.startsWith('file:')||document.querySelector(a.hash))"
        )
        print(
            width,
            "OK",
            t.locator("table").count(),
            "tables and",
            t.locator("a").count(),
            "links",
        )
        t.close()
    b.close()
print(
    len(json.loads(Path("data/sites.geojson").read_text(encoding="utf8"))["features"]),
    "anchors",
)

with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
    b = launch(p)
    for width in (1320, 390):
        page = b.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda e, log=errors: log.append(str(e)))
        page.goto(Path("FieldLog.html").resolve().as_uri())
        page.fill("[name=approach]", "east_in")
        for n, a in enumerate(["0", "1", "1", "0", "0"]):
            page.fill("[name=time]", f"2026-12-01T18:{min(3, n) * 5:02d}")
            page.select_option("[name=access]", "open")
            page.select_option("[name=queue_at_marker]", a)
            page.click("button.primary")
            if n < 4:
                assert "Saved at" in page.inner_text("#notice"), page.inner_text(
                    "#notice"
                )
        assert not errors and "Duplicate entry" in page.inner_text("#notice")
        page.reload()
        assert page.inner_text("#stats").startswith("4 saved")
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        with page.expect_download() as dl:
            page.click("#save")
        path = Path(tmp) / "log.csv"
        dl.value.save_as(path)
        cmd = [
            sys.executable,
            "-m",
            "src.collect",
            "--db",
            str(Path(tmp) / "temp.sqlite"),
        ]
        subprocess.run(cmd + ["observations", str(path)], check=True)
        subprocess.run(cmd + ["export", "--folder", tmp], check=True)
        assert (Path(tmp) / "labelled.csv").read_text().splitlines()[1].endswith(",1")
        print("Form integration OK", width)
        page.close()
    b.close()

with sync_playwright() as p:
    b = launch(p)
    for w in (1340, 390):
        page = b.new_page(viewport={"width": w, "height": 1020})
        errors = []
        page.on("pageerror", lambda e, log=errors: log.append(str(e)))
        page.goto(Path("Traffic.html").resolve().as_uri())
        assert not errors, errors
        assert page.inner_text("#extra") == "+33.4%"
        assert page.locator("#heat button").count() == 144
        page.select_option("#group", "weekday")
        assert page.locator("#heat button").count() == 168
        page.locator("#heat button").first.click()
        assert "Monday" in page.inner_text("#insight")
        page.click("#prev")
        assert "23:00" in page.inner_text("#clock")
        page.click("#next")
        page.locator("#hour").press("ArrowRight")
        assert "01:00" in page.inner_text("#clock")
        page.locator("#roadMap [data-id=ben] circle").last.click()
        assert "Context site" in page.inner_text("#focus")
        page.select_option("#layer", "major")
        assert not page.locator("#roadMap path").first.get_attribute("d")
        page.select_option("#group", "sites")
        page.locator('#heat button[data-hour="18"][data-row="god"]').click()
        assert "Godowlia" in page.inner_text("#focus")
        page.locator(".pick[data-id=gir]").click()
        assert "580 m" in page.inner_text("#focus")
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        print("Atlas passed", w)
    b.close()

with sync_playwright() as p:
    b = launch(p)
    for width in (1340, 390):
        page = b.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda e, log=errors: log.append(str(e)))
        page.goto(Path("Forecast.html").resolve().as_uri())
        assert not errors, errors
        assert page.locator("#date option").count() == 29
        assert page.locator("#plot polygon").count() > 0
        assert "Ridge" in page.inner_text("#errors .best")
        assert "4.37" in page.inner_text("#errors .best")
        page.select_option("#date", "2019-10-06")
        assert "Sunday" in page.inner_text("#dayTitle")
        page.locator("#time").press("Home")
        assert page.input_value("#time") == "0"
        page.click("#plot")
        assert int(page.input_value("#time")) > 0
        page.click("#worst")
        assert page.evaluate(
            "rows.every(r=>Math.abs(r[1]-r[2])<=Math.abs(rows[slider.value][1]-rows[slider.value][2]))"
        )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        print("Forecast passed", width)
    b.close()

with sync_playwright() as p:
    b = launch(p)
    for width in (1340, 390, 320):
        page = b.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda e, log=errors: log.append(str(e)))
        page.on(
            "request",
            lambda req, log=errors: (
                log.append(req.url) if req.url.startswith("http") else None
            ),
        )
        page.goto(Path("Cascade.html").resolve().as_uri())
        assert "Synthetic" in page.locator("header").text_content()
        assert page.locator("#chart polyline").count() == 2
        assert page.inner_text("#verdict") == "Gain in this simulation"
        assert "580 m" in page.inner_text("#distance")
        page.locator("#age").press("End")
        assert "90 min" in page.inner_text("#rate")
        page.click("#swap")
        assert page.inner_text("#from") == "Godowlia"
        assert "302 m" in page.inner_text("#distance")
        assert page.inner_text("#truth") == "0.000"
        page.select_option("#days", "120")
        assert page.inner_text("#verdict") == "No reliable gain"
        page.select_option("#scenario", "independent")
        page.click("#swap")
        assert page.inner_text("#planted") == "None"
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        print("Cascade study passed", width)
        page.close()
    b.close()
