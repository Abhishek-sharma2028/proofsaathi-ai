"""Run against a listening app with a synthetic Chrome camera, never a real webcam."""

import io
import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine

base = os.getenv("BASE_URL", "http://127.0.0.1:8791")
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    path = Path(tmp) / "form.y4m"
    form = next(engine.images(engine.sample("Application form")))[0]
    raw = cv2.cvtColor(np.array(form.resize((900, 1280))), cv2.COLOR_RGB2YUV_I420)
    path.write_bytes(
        b"YUV4MPEG2 W900 H1280 F10:1 Ip A1:1 C420jpeg\n"
        + (b"FRAME\n" + raw.tobytes()) * 3
    )
    browser = pw.chromium.launch(
        channel="chrome",
        args=[
            "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-video-capture={path}",
        ],
    )
    page = browser.new_page(viewport={"width": 360, "height": 570}, permissions=[])
    errors, sent = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda r: sent.append(r.url) if r.method == "POST" else None)
    page.goto(base, timeout=120000)

    def click(name):
        page.get_by_role("button", name=name, exact=True).last.click()

    click("Create a case")
    page.locator("[name=title]").fill("Camera test")
    click("Scan checklist")
    page.get_by_text("Camera unavailable", exact=False).wait_for()
    listing = next(engine.images(page.request.get(base + "/example/list").body()))[0]
    buf = io.BytesIO()
    listing.save(buf, format="PNG")
    page.locator("#scanner input").set_input_files(
        dict(name="check.png", mimeType="image/png", buffer=buf.getvalue())
    )
    expect(page.locator("#confirmScan")).to_be_in_viewport()
    assert not sent
    click("Read scan")
    page.locator(".importInfo strong").wait_for(timeout=90000)
    assert page.locator("[name=requirements]").input_value().splitlines() == engine.REQ
    print("Permission denied fallback and checklist OCR passed")
    page.locator("[name=requirements]").fill("Application form")
    click("Create and analyze")
    page.get_by_text("No matching document", exact=False).first.wait_for()
    click("Upload files")
    page.context.grant_permissions(["camera"])
    click("Scan document")
    shutter = page.locator("#capture")
    expect(shutter).to_be_enabled(timeout=10000)
    page.evaluate(
        "window.track=document.querySelector('video').srcObject.getVideoTracks()[0]"
    )
    sent.clear()
    click("Capture photo")
    assert page.evaluate("track.readyState==='ended'")
    click("Rotate")
    assert page.evaluate("document.querySelector('canvas').width===1280")
    click("Retake")
    expect(shutter).to_be_enabled(timeout=10000)
    page.keyboard.press("Escape")
    page.locator("#scanner").wait_for(state="detached")
    click("Scan document")
    expect(shutter).to_be_enabled(timeout=10000)
    click("Capture photo")
    assert not sent
    assert page.locator("#scanner").evaluate("el=>el.scrollWidth<=el.clientWidth")
    expect(page.locator("#confirmScan")).to_be_in_viewport()
    click("Upload scan")
    page.get_by_text("Page 1", exact=False).first.wait_for(timeout=90000)
    assert len([r for r in sent if r.endswith("/upload")]) == 1
    click("Overview")
    page.get_by_text("100%", exact=False).first.wait_for()
    assert not errors, errors
    print("Capture, rotate, retake, cancel, single upload and matching passed")
    browser.close()
