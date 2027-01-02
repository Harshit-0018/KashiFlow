"""Run with python -m scripts.console_checks after npm --prefix web run build."""

import os
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

import uvicorn
from playwright.sync_api import expect, sync_playwright

from src.server import create_app


@contextmanager
def serve(root):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(
            create_app(root / "tests.sqlite"), log_level="error", ws="none"
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.025)
            assert server.started
            yield f"http://127.0.0.1:{port}/"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def check(browser, url, width, folder):
    page = browser.new_page(viewport={"width": width, "height": 960})
    page.set_default_timeout(7000)
    issues = []
    page.on("pageerror", lambda e: issues.append(str(e)))
    page.on(
        "console", lambda m: issues.append(m.text[:200]) if m.type == "error" else None
    )

    def route(request):
        address = urlparse(request.request.url)
        if (
            address.scheme in ("file", "data", "blob")
            or address.netloc == urlparse(url).netloc
        ):
            request.continue_()
        else:
            issues.append(address.netloc)
            request.abort()

    page.route("**/*", route)
    local = url.startswith("http:")

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
            page.url
        )
        assert not issues, issues

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    page.goto(url)
    expect(page.locator(".stat strong").first).to_have_text("+33.4%")
    expect(page.locator(".map-pin")).to_have_count(6)
    expect(page.locator(".junction")).to_have_count(4)
    fits()
    click("Data guide")
    expect(page.locator("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    click("Previous hour")
    expect(page.locator(".time")).to_contain_text("17:00")
    page.get_by_label("Hour of day").press("Home")
    expect(page.locator(".time")).to_contain_text("00:00")
    click("Play hours")
    expect(page.locator(".time")).to_contain_text("01:00")
    click("Pause playback")
    page.locator(".ticks button").nth(3).click()
    page.locator(".map-pin.ben span").click()
    expect(page.locator(".detail h2")).to_have_text("Benia Bagh")
    page.locator(".junction").nth(1).click()
    expect(page.locator(".detail h2")).to_have_text("Godowlia")
    click("All roads")
    click("Major roads")
    click("Zoom in")
    click("Fit all locations")
    click("Expand map")
    expect(page.locator(".expanded")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator(".expanded")).to_have_count(0)
    with page.expect_download() as event:
        page.locator(".heading .btn").click()
    event.value.save_as(folder / "network.csv")
    assert len((folder / "network.csv").read_text().splitlines()) == 169

    page.locator('a[href="#forecast"]').click()
    expect(page.locator(".stat strong").first).to_have_text("+37.3%")
    page.get_by_label("Test day").select_option("2019-10-06")
    click("Biggest miss")
    assert float(page.locator(".stat strong").last.inner_text()) > 5
    page.get_by_label("Replay interval").press("Home")
    with page.expect_download() as event:
        click("Export day")
    assert "2019-10-06" in event.value.suggested_filename
    fits()
    page.locator('a[href="#cascade"]').click()
    expect(page.locator(".flow b").first).to_have_text("Girjaghar")
    click("Swap")
    expect(page.locator(".flow b").first).to_have_text("Godowlia")
    page.get_by_label("Study length").select_option("120")
    page.get_by_label("Scenario").select_option("independent")
    page.get_by_label("Minutes after onset").press("End")
    expect(page.locator(".readout")).to_contain_text("90 min")
    expect(page.locator(".side h2").first).to_have_text("No reliable gain")
    fits()
    page.locator('a[href="#reviews"]').click()
    expect(page.locator(".hero-choice")).to_have_text("Godowlia")
    click("Reveal next 15 minutes")
    expect(page.locator(".outcome .badge")).to_have_text("Hit")
    page.get_by_label("Decision time").select_option("4")
    expect(page.locator(".eyebrow")).to_contain_text("18:20")
    expect(page.locator(".outcome")).to_have_count(0)
    page.locator(".choices button").nth(1).click()
    page.locator("textarea").fill("Look at Sonarpura")
    click("Record review")
    expect(page.locator(".outcome .badge")).to_have_text("Miss")
    expect(page.locator(".outcome p")).to_contain_text("Sonarpura Road")
    fits()
    with page.expect_download() as event:
        click("Incident summary")
    event.value.save_as(folder / "review.txt")
    text = (folder / "review.txt").read_text()
    assert "Simulated" in text and "Miss" in text and "Look at Sonarpura" in text
    if local:
        with page.expect_download() as event:
            page.get_by_text("Export full JSON").click()
        assert event.value.suggested_filename.endswith(".json")
    page.reload()
    expect(page.locator(".hero-choice")).to_have_text("Godowlia")
    expect(page.locator(".history")).to_have_count(1 if local else 0)
    if local:
        page.locator(".history").first.click()
        expect(page.locator("blockquote")).to_have_text("Look at Sonarpura")
    fits()
    page.close()
    print("FastAPI" if local else "Portable", "passed", width, flush=True)


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
        for width in (1366, 390, 320):
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                with serve(folder) as url:
                    check(browser, url, width, folder)
                check(browser, Path("Dashboard.html").resolve().as_uri(), width, folder)
        browser.close()
