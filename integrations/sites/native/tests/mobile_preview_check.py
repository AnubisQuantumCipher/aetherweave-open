"""Optional real-browser test of only a disposable local Worker.
Run from integrations/sites/native after building the worker and starting
node tests/mobile-preview.mjs --synthetic-test-only. Requires Playwright
and a compatible locally installed headless Chromium. No live Site access.
"""
from playwright.sync_api import sync_playwright, expect
import time, os, json

def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get("AETHERWEAVE_TEST_CHROMIUM"),args=["--disable-dev-shm-usage"]+(["--no-sandbox"] if os.environ.get("AETHERWEAVE_TEST_CONTAINER_NO_SANDBOX")=="1" else []))
        context=browser.new_context(viewport={"width":390,"height":844},device_scale_factor=3,is_mobile=True,has_touch=True)
        # Match a fixed synthetic seed for a reproducible first-year route; the
        # application still executes its ordinary one-tap start and real rules.
        context.add_init_script("Object.defineProperty(Crypto.prototype, 'getRandomValues', {value: a => { a[0]=42; return a; }});")
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith("http://127.0.0.1:8789/") else route.abort())
        page=context.new_page()
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        req=[]
        page.on("request",lambda r: req.append(r.post_data_json) if r.method=="POST" and r.url.endswith("/play") else None)
        start=time.monotonic()
        page.goto("http://127.0.0.1:8789",wait_until="domcontentloaded")
        expect(page.locator("#start")).to_be_visible(timeout=30000)
        def fit():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            for button in page.locator("button:visible").all():
                box=button.bounding_box()
                assert box and box["height"]>=44,(button.inner_text(),box)
        fit()
        page.locator("#start").tap()
        expect(page.locator("#guided-open")).to_be_visible(timeout=30000)
        expect(page.locator("#save-note")).to_contain_text("Saved revision 1")
        before=page.locator("#name").inner_text()
        assert "age 5" in before
        page.locator("#guided-open").tap()
        expect(page.locator("#name")).to_have_text("Your first year")
        expect(page.locator(".plan-choice")).to_have_count(3)
        fit()
        print("Actual 390px mobile viewport first guide seconds:",round(time.monotonic()-start,3),flush=True)
        count=len(req)
        pick=page.locator(".plan-choice button").first
        page.once("dialog",lambda d:d.dismiss())
        pick.tap()
        assert len(req)==count
        page.once("dialog",lambda d:d.accept())
        pick.tap()
        expect(page.locator("#save-note")).to_contain_text("Saved revision 2",timeout=30000)
        expect(page.locator("#name")).to_contain_text("age 6")
        expect(page.locator("#guide-title")).to_have_text("Pick up your saved life")
        card=page.locator("#name").inner_text()
        page.reload(wait_until="domcontentloaded")
        expect(page.locator("#name")).to_have_text(card)
        expect(page.locator("#save-note")).to_contain_text("Saved revision 2")
        page.locator("#guided-open").tap()
        expect(page.locator("#name")).to_have_text("Pick up your life")
        expect(page.locator("#story")).to_contain_text("Evidence #")
        fit()
        count=len(req)
        expand=page.get_by_role("button",name="See all",exact=False)
        if expand.is_visible():
            expand.tap()
            assert page.locator(".plan-choice").count()>3 and len(req)==count
        # The actual native Worker serves both read-only views and exportable
        # journal pages; no click on these controls may commit a year.
        page.locator("#journal").tap()
        expect(page.locator("#name")).to_have_text("Life journal · revision 2")
        expect(page.locator("#story")).to_contain_text("[#")
        with page.expect_download() as download_event:
            page.get_by_role("button",name="Download this journal page").tap()
        download=download_event.value
        assert download.suggested_filename.startswith("aetherweave-journal-r2-")
        with open(download.path(),encoding="utf-8") as f:
            journal=json.load(f)
        assert journal["revision"]==2 and journal["format"]=="aetherweave-life-journal-v1"
        assert journal["events"] and all("event_index" in e for e in journal["events"])
        page.locator("#recap").tap()
        expect(page.locator("#name")).to_have_text("Life briefing · revision 2")
        expect(page.locator("#save-note")).to_contain_text("Saved revision 2")
        assert req[-1]=={"name":"life_recap","args":{"opt_in":True}}
        page.locator("#refresh").tap()
        expect(page.locator("#name")).to_have_text(card)
        expect(page.locator("#save-note")).to_contain_text("Saved revision 2")
        print("REAL BROWSER JOURNAL PASS: exact revision, JSON evidence page download, opt-in briefing; no advancement.",flush=True)
        for width in (320, 768):
            page.set_viewport_size({"width":width,"height":844})
            fit()
        assert not errors,errors
        print("REAL CHROMIUM PASS: mobile layout, minimum touch targets, one-tap start, bounded guide, cancel no write, explicit year, reload same revision and recorded evidence.",flush=True)
        context.close();browser.close()


if __name__ == "__main__":
    main()
