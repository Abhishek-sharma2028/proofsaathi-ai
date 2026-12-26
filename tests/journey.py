"""Run against a listening server. Only generates and uploads fictional data."""

import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from pypdfium2 import PdfDocument

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8787")
movie = "--record" in sys.argv
Path("data").mkdir(exist_ok=True)


def run(browser, mobile=False):
    errors = []
    size = dict(width=390, height=844) if mobile else dict(width=1360, height=900)
    ctx = browser.new_context(
        viewport=size,
        **(dict(record_video_dir="data", record_video_size=size) if movie else {}),
    )
    t = ctx.new_page()
    t.on("pageerror", lambda e: errors.append(str(e)))
    t.set_default_timeout(25000)
    t.on("dialog", lambda d: d.accept())

    def shot(sec=2):
        if movie:
            t.wait_for_timeout(sec * 1000)
        assert t.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def click(name, pg=t):
        loc = pg.get_by_role("button", name=name, exact=True).last
        if movie:
            loc.scroll_into_view_if_needed()
        if movie:
            loc.hover()
            t.wait_for_timeout(400)
        loc.click()

    def see(s, pg=t):
        pg.get_by_text(s, exact=False).first.wait_for()

    t.goto(BASE, timeout=120000)
    see("Try sample case")
    shot(5)
    if not movie:
        t.screenshot(path="docs/mobile.png" if mobile else "docs/home.png")
        click("Privacy" if not mobile else "हिंदी")
        if not mobile:
            click("Close")
        else:
            click("EN")
    click("Try sample case")
    see("Meera Rao")
    shot(4)
    owner = t.url
    if not mobile:
        t.screenshot(path="docs/workspace.png")
    click("Evidence graph")
    shot(4)
    t.locator(".graph .source").first.click()
    see("Extracted fields")
    shot(4)
    click("Overview")
    click("Use corrected form")
    see("75%")
    shot(3)
    click("Request file")
    shot(3)
    t.locator("input[type=checkbox]").check()
    click("Approve & create link")
    addr = t.locator("dialog a").get_attribute("href")
    shot(3)
    click("Close")
    other = t if movie else browser.new_page(viewport=size)
    other.goto(addr)
    see("Incorrect file", other)
    shot(3)
    click("Incorrect file", other)
    see("Replacement insufficient", other)
    shot(5)
    if movie:
        t.goto(owner)
        see("Received Travel itinerary")
        click("Activity")
        shot(5)
        t.goto(addr)
    else:
        see("Received Travel itinerary")
    click("Correct file", other)
    see("Evidence verified", other)
    shot(3)
    if movie:
        t.goto(owner)
    else:
        other.close()
    see("100%")
    see("Review package")
    shot(4)
    click("Activity")
    shot(3)
    click("Review package")
    shot(4)
    click("Approve package")
    with t.expect_download() as result:
        t.get_by_text("Download PDF").click()
    target = "data/verified.pdf"
    result.value.save_as(target)
    with PdfDocument(target) as pdf:
        assert len(pdf) >= 6
        print(size, "PDF pages", len(pdf))
    shot(3)
    if movie:
        t.goto(BASE + "/api/c/" + owner.split("/")[-1] + "/file/package")
        shot(4)
        t.goto(BASE)
        shot(2)
    else:
        click("My cases")
        see("Private to this browser")
        click("New case")
        t.locator("[name=title]").fill("Manual checklist")
        click("Example checklist")
        click("Create and analyze")
        see("No matching document")
        click("Upload files")
        t.locator("#files").set_input_files(
            dict(
                name="form.pdf",
                mimeType="application/pdf",
                buffer=ctx.request.get(BASE + "/example/fix").body(),
            )
        )
        see("Page 1")
        click("Overview")
        see("25%")
        click("Edit checklist")
        t.locator("#edit textarea").fill("Application form")
        click("Preview changes")
        see("25% → 100%")
        click("Confirm checklist")
        see("Review package")
        click("Documents")
        click("Remove file")
        click("Overview")
        see("No matching document")
        click("Settings")
        click("Close")
    assert not errors, errors
    ctx.close()
    if movie:
        t.video.save_as("data/demo.webm")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("BROWSER", "chrome"))
    run(browser)
    if not movie:
        run(browser, True)
    browser.close()
