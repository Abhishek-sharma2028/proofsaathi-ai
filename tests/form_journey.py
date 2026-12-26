"""Browser journey and real export assertions with fictional examples only."""

import os, io, sys, time
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from PIL import Image

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8787")
record = "--record" in sys.argv


def run(browser, mobile):
    size = dict(width=390, height=844) if mobile else dict(width=1440, height=960)
    opts = dict(record_video_dir="data", record_video_size=size) if record else {}
    ctx = browser.new_context(viewport=size, **opts)
    if record:
        ctx.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{
        const arrow=document.createElement('div')
        arrow.style.cssText='pointer-events:none;position:fixed;z-index:999999;top:0;left:0;filter:drop-shadow(1px 3px 3px #13272e55);transition:transform .65s cubic-bezier(.22,.65,.22,1);transform:translate(620px,420px)'
        arrow.innerHTML='<svg width="32" height="38" viewBox="0 0 32 38"><path d="M2 2L28 21L17 22L23 33L16 36L11 25L3 32Z" fill="#092b30" stroke="white" stroke-width="2"/></svg>'
        document.body.append(arrow);
        document.addEventListener('mousemove',e=>{
        const parent=document.querySelector('dialog[open]')||document.body
        if(parent!==arrow.parentNode)parent.append(arrow)
        arrow.style.transform='translate('+e.clientX+'px,'+e.clientY+'px)'})
        document.addEventListener('mousedown',()=>arrow.firstChild.animate([{transform:'scale(1)'},{transform:'scale(.72)'},{transform:'scale(1)'}],{duration:260}))
        })""")
    start = time.perf_counter()
    t = ctx.new_page()
    errors = []
    t.on("pageerror", lambda e: errors.append(str(e)))
    t.on("console", lambda e: print(e.text[:120]) if e.type == "error" else None)
    t.set_default_timeout(45000)

    def wait(ms=1200):
        if record:
            t.wait_for_timeout(ms)

    def click(s):
        b = t.get_by_role("button", name=s, exact=True).last
        if record:
            b.scroll_into_view_if_needed()
            b.hover()
            wait(850)
            print(round(time.perf_counter() - start, 2), s)
        b.click()
        wait()

    def ready():
        t.locator(".paper img").wait_for()
        t.locator(".sheets img").evaluate_all(
            "els => Promise.all(els.map(i=>i.decode()))"
        )
        assert t.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def save(label):
        if record:
            t.get_by_role("link", name=label, exact=True).hover()
            wait(850)
            print(round(time.perf_counter() - start, 2), label)
        with t.expect_download() as dl:
            t.get_by_role("link", name=label, exact=True).click()
        return dl.value.path().read_bytes()

    try:
        t.goto(BASE, timeout=120000)
        wait(1800)
        click("Smart Form Filling")
        click("Try sample form")
        ready()
        wait()
        click("Add sample evidence")
        t.get_by_text("Conflict", exact=True).first.wait_for()
        ready()
        wait(1800)
        assert "1 open" not in t.locator(".metrics").inner_text()
        if not mobile:
            click("Compare")
            ready()
            wait(1800)
            click("Filled only")
        if record:
            t.locator(".studio").scroll_into_view_if_needed()
            wait(1100)
        click("Inspect Applicant name")
        wait(1600)
        click("Mira Rao")
        click("Confirm value")
        ready()
        click("Inspect Phone")
        t.locator("#smartValue").press_sequentially(
            "0000000000", delay=110 if record else 1
        )
        click("Confirm value")
        ready()
        wait(1600)
        if not record:
            t.reload()
            ready()
            if not mobile:
                t.locator(".smart").first.screenshot(path="docs/form-review.png")
            else:
                t.screenshot(path="docs/form-mobile.png")
        if record:
            t.locator(".studio").scroll_into_view_if_needed()
            wait(1700)
        click("Approve form")
        ready()
        filled = save("Download filled PDF")
        r = PdfReader(io.BytesIO(filled))
        fields = r.get_fields()
        assert fields["Applicant name"]["/V"] == "Mira Rao"
        assert fields["Receipt attached"]["/V"] == "/Yes"
        assert fields["Phone"]["/V"] == "0000000000"
        assert fields["Employee ID"]["/V"] == "MK-2048"
        wait()
        assert len(PdfReader(io.BytesIO(save("Combined package"))).pages) == 3
        if record:
            t.locator(".smart summary").click()
            t.locator(".smart details").scroll_into_view_if_needed()
            print(round(time.perf_counter() - start, 2), "Timeline")
            wait(3400)
        if not record:
            for link in ("Page PNG", "Page JPEG"):
                Image.open(io.BytesIO(save(link))).verify()
            for link in ("Field report", "Missing report"):
                assert b'"approved":true' in save(link)
            assert save("Original") == ctx.request.get(BASE + "/samples/blank").body()
        wait(1800)
        assert not errors, errors
        print(size, "verified native form, approval and package")
    except Exception:
        print(errors, t.locator("body").inner_text()[-850:])
        t.screenshot(path="data/form-error.png")
        raise
    finally:
        ctx.close()
        if record:
            t.video.save_as("data/form-walk.webm")


with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome")
    run(b, False)
    if not record:
        run(b, True)
    b.close()
