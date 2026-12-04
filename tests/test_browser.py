"""Run against a local dashboard using RADAR_TEST_URL."""
import os
import pytest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


@pytest.mark.skipif(not os.getenv("RADAR_TEST_URL"), reason="requires a running dashboard")
def test_dashboard_in_browser(request):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000)
        page = browser.new_page(viewport={"width":1280,"height":900})
        errors = []
        page.on("pageerror",lambda err: errors.append(str(err)))
        url = os.environ["RADAR_TEST_URL"]
        if url == "built":
            server = ThreadingHTTPServer(("127.0.0.1",0), partial(SimpleHTTPRequestHandler,directory="dist"))
            Thread(target=server.serve_forever,daemon=True).start()
            request.addfinalizer(server.server_close)
            request.addfinalizer(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}/"
        page.goto(url)
        page.get_by_role("button",name="All",exact=True).click()
        card = page.locator("article").first
        card.locator("select").select_option("Interested")
        job = card.locator("h3").inner_text()
        page.reload()
        page.get_by_role("button",name="All",exact=True).click()
        assert page.locator("article").first.locator("h3").inner_text() == job
        assert page.locator("article").first.locator("select").input_value() == "Interested"
        page.get_by_role("button",name="Filters",exact=True).click()
        page.get_by_label("Source",exact=True).select_option("Intern List")
        assert "Intern List" in page.locator("article .record").first.inner_text()
        page.get_by_label("Switch color theme").click()
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors
        browser.close()

