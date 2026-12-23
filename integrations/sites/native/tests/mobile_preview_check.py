"""Optional real-browser test of only a disposable local Worker.
Run from integrations/sites/native after building the worker and starting
node tests/mobile-preview.mjs --synthetic-test-only. Requires Playwright
and a compatible locally installed headless Chromium. No live Site access.
"""
from playwright.sync_api import sync_playwright, expect
import time, os, json, hashlib

def main():
    origin="http://127.0.0.1:8789"
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get("AETHERWEAVE_TEST_CHROMIUM"),args=["--disable-dev-shm-usage"]+(["--no-sandbox"] if os.environ.get("AETHERWEAVE_TEST_CONTAINER_NO_SANDBOX")=="1" else []))
        context=browser.new_context(viewport={"width":390,"height":844},device_scale_factor=3,is_mobile=True,has_touch=True,extra_http_headers={"X-AetherWeave-Test-Owner":"synthetic-local-browser-a"})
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
        page.once("dialog",lambda d:d.accept())
        page.locator("#start").tap()
        expect(page.locator("#guided-open")).to_be_visible(timeout=30000)
        expect(page.locator("#save-note")).to_contain_text("Saved revision 1")
        before=page.locator("#name").inner_text()
        # A contact scene must not offer an impossible invitation or adult goal.
        page.locator("#contacts").tap()
        page.get_by_role("button",name="Rafa Rivera",exact=True).tap()
        expect(page.locator("#story")).to_contain_text("Invitation unavailable")
        expect(page.locator("#story")).to_contain_text("Shared goal unavailable")
        assert page.get_by_role("button",name="Preview inviting",exact=False).count()==0
        assert page.get_by_role("button",name="Check eligibility and preview shared goal").count()==0
        expect(page.locator("#save-note")).to_contain_text("Saved revision 1")
        page.locator("#refresh").tap()
        expect(page.locator("#name")).to_have_text(before)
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
        # The same synthetic account in a separate browser context sees exactly
        # the committed card. A different synthetic account starts empty.
        desktop=browser.new_context(viewport={"width":1024,"height":768},extra_http_headers={"X-AetherWeave-Test-Owner":"synthetic-local-browser-a"})
        other=desktop.new_page()
        other.goto(origin,wait_until="domcontentloaded")
        expect(other.locator("#name")).to_have_text(card)
        expect(other.locator("#save-note")).to_contain_text("Saved revision 2")
        def mcp(ctx,name,args):
            r=ctx.request.post(origin+"/mcp",headers={"Origin":origin,"Content-Type":"application/json","Mcp-Method":"tools/call"},data={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}})
            assert r.ok,r.text()
            result=r.json()["result"];assert not result.get("isError"),result
            return result["structuredContent"]
        read=mcp(desktop,"show_life_card",{})
        assert read["card"]["revision"]==2 and read["card"]["age"]==6
        spoken=mcp(desktop,"voice_plan",{})
        assert spoken["revision"]==2
        assert mcp(desktop,"show_life_card",{})["card"]==read["card"]
        page.locator("#checkpoint summary").tap()
        with page.expect_download() as ev:
            page.locator("#export-save").tap()
        saved=ev.value
        with open(saved.path(),encoding="utf-8") as f: envelope=json.load(f)
        assert envelope["revision"]==2 and hashlib.sha256(envelope["checkpoint"].encode()).hexdigest()==envelope["checkpoint_sha256"]
        fresh=browser.new_context(viewport={"width":390,"height":844},has_touch=True,is_mobile=True,extra_http_headers={"X-AetherWeave-Test-Owner":"synthetic-local-browser-b"})
        blank=fresh.new_page();blank.goto(origin,wait_until="domcontentloaded")
        expect(blank.locator("#start")).to_be_visible()
        assert mcp(fresh,"show_life_card",{})["card"]["revision"]==0
        blank.locator("#checkpoint summary").tap()
        blank.locator("#save-file").set_input_files(saved.path())
        blank.once("dialog",lambda d:d.accept())
        blank.locator("#restore").tap()
        expect(blank.locator("#save-note")).to_contain_text("Saved revision 2",timeout=30000)
        expect(blank.locator("#name")).to_have_text(card)
        restored=mcp(fresh,"show_life_card",{})
        assert restored["card"]["revision"]==2 and restored["card"]["age"]==6
        assert restored["epoch"]!=read["epoch"]
        assert mcp(desktop,"show_life_card",{})==read

        # Actual resource bytes in a sandboxed browser iframe, on a deliberately
        # read-only test host, not the OpenAI ChatGPT host or physical device.
        resource=desktop.request.post(origin+"/mcp",headers={"Origin":origin,"Content-Type":"application/json","Mcp-Method":"resources/read"},data={"jsonrpc":"2.0","id":2,"method":"resources/read","params":{"uri":"ui://aetherweave/turn.html"}})
        assert resource.ok
        res=resource.json()["result"]["contents"][0]
        assert res["mimeType"]=="text/html;profile=mcp-app"
        dashboard=context.new_page()
        dashboard.goto(origin)
        dashboard.set_viewport_size({"width":320,"height":844})
        dashboard.set_content('<style>body{margin:0}iframe{width:100%;height:100vh;border:0}</style><iframe id="card" title="Synthetic test card" sandbox="allow-scripts"></iframe>')
        dashboard.evaluate("""html => {
          const frame=document.querySelector('#card'); window.syntheticReads=[];
          addEventListener('message',async e=>{
            if(e.source!==frame.contentWindow||e.data?.jsonrpc!=='2.0')return;
            const m=e.data; const reply=result=>frame.contentWindow.postMessage({jsonrpc:'2.0',id:m.id,result},'*');
            if(m.method==='ui/initialize'){reply({});return;}
            if(m.method!=='tools/call')return;
            if(m.params?.name!=='show_life_card'){frame.contentWindow.postMessage({jsonrpc:'2.0',id:m.id,error:{code:-32601,message:'Read-only test host'}},'*');return;}
            window.syntheticReads.push(m.params.name);
            const r=await fetch('/mcp',{method:'POST',headers:{'Content-Type':'application/json','Mcp-Method':'tools/call'},body:JSON.stringify({jsonrpc:'2.0',id:m.id,method:'tools/call',params:m.params})});
            const data=await r.json();reply(data.result);
          }); frame.srcdoc=html;
        }""",res["text"])
        frame=dashboard.frame_locator("#card")
        expect(frame.get_by_role("button",name="Load saved life")).to_be_visible()
        frame.get_by_role("button",name="Load saved life").tap()
        expect(frame.locator("#title")).to_have_text(read["card"]["name"],timeout=30000)
        expect(frame.locator("#when")).to_contain_text("2001")
        assert dashboard.evaluate("window.syntheticReads")==["show_life_card"]
        assert dashboard.locator("#card").bounding_box()["width"]<=320
        child=dashboard.frames[-1];assert child.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert mcp(desktop,"show_life_card",{})==read
        dashboard.close()
        print("REAL CHROMIUM MCP-APPS RESOURCE PASS: exact HTML, sandboxed synthetic host, no initial notification, read-only reconnect and mobile width.",flush=True)
        # New visual uses its own resource; ordinary questions are widget-free.
        tools=desktop.request.post(origin+"/mcp",headers={"Origin":origin,"Content-Type":"application/json","Mcp-Method":"tools/list"},data={"jsonrpc":"2.0","id":5,"method":"tools/list","params":{}}).json()["result"]["tools"]
        by_name={t["name"]:t for t in tools}
        for name in ("show_life_card","family_tree","relationship_contacts","relationship_scene","chronicle_summary"):
            assert "_meta" not in by_name[name]
        uri=by_name["render_chronicle"]["_meta"]["ui"]["resourceUri"]
        response=desktop.request.post(origin+"/mcp",headers={"Origin":origin,"Content-Type":"application/json","Mcp-Method":"resources/read"},data={"jsonrpc":"2.0","id":6,"method":"resources/read","params":{"uri":uri}})
        assert response.ok
        html=response.json()["result"]["contents"][0]["text"]
        # Create one actual recorded promise on the disposable restored account,
        # then render four distinct cards from that one committed snapshot.
        contacts=mcp(fresh,"relationship_contacts",{})["contacts"]
        target=next(c["id"] for c in contacts if any(
            o["id"]=="make_promise" for o in mcp(fresh,"relationship_scene",{"target_id":c["id"]})["choices"]))
        promise=mcp(fresh,"relationship_interact",{"revision":2,"epoch":restored["epoch"],
                   "target_id":target,"action":"make_promise","evidence":None})
        assert promise["revision"]==3
        preview_state=mcp(fresh,"show_life_card",{})
        import pathlib
        shotdir=pathlib.Path(os.environ.get("AETHERWEAVE_CHRONICLE_SCREENSHOTS","chronicle-screenshots"))
        shotdir.mkdir(parents=True,exist_ok=True)
        captures=[]
        for key,heading in (("life","Current chapter"),("family","The living family"),("threads","Promises to keep"),("finances","Liquid savings")):
            actual=mcp(fresh,"render_chronicle",{"view":key})
            assert actual==mcp(fresh,"chronicle_summary",{"view":key}) and actual["revision"]==3
            ch=fresh.new_page();ch.goto(origin);ch.set_viewport_size({"width":390,"height":844})
            ch.set_content('<style>body{margin:0}iframe{width:100%;height:760px;border:0;display:block}</style><iframe id="chronicle" sandbox="allow-scripts" title="Living Chronicle"></iframe>')
            ch.evaluate("""({html,actual})=>{
              const frame=document.querySelector('#chronicle');window.reads=[];
              const send=x=>frame.contentWindow.postMessage({jsonrpc:'2.0',...x},'*');
              window.changeTheme=theme=>send({method:'ui/notifications/host-context-changed',params:{theme}});
              addEventListener('message',async e=>{
                if(e.source!==frame.contentWindow||e.data?.jsonrpc!=='2.0')return;
                const m=e.data;
                if(m.method==='ui/initialize'){send({id:m.id,result:{hostContext:{theme:'dark'}}});send({method:'ui/notifications/tool-result',params:{structuredContent:actual}});return;}
                if(m.method==='ui/notifications/size-changed'){const h=m.params?.height;if(Number.isInteger(h)&&h>0&&h<3000)frame.style.height=(h+6)+'px';return;}
                if(m.method!=='tools/call')return;
                window.reads.push([m.params.name,m.params.arguments.view]);
                if(m.params.name!=='chronicle_summary'||m.params.arguments.view!==actual.view){send({id:m.id,error:{code:-32601,message:'Read-only current view only'}});return;}
                const r=await fetch('/mcp',{method:'POST',headers:{'Content-Type':'application/json','Mcp-Method':'tools/call'},body:JSON.stringify({jsonrpc:'2.0',id:m.id,method:'tools/call',params:m.params})});
                const data=await r.json();send({id:m.id,result:data.result});
              });frame.srcdoc=html;
            }""",{"html":html,"actual":actual})
            view=ch.frame_locator("#chronicle")
            expect(view.locator("#title")).to_have_text(actual["name"],timeout=30000)
            expect(view.get_by_text(heading,exact=True).first).to_be_visible(timeout=30000)
            expect(view.locator("#identity")).to_contain_text("Saved revision 3")
            assert ch.evaluate("window.reads")==[]
            child=ch.frames[-1]
            expect(view.locator("html")).to_have_attribute("data-theme","dark")
            for width in (320,390):
                ch.set_viewport_size({"width":width,"height":844})
                assert child.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
                assert view.get_by_role("button").count()==1
                assert view.get_by_role("button",name="Refresh this view").bounding_box()["height"]>=44
            for theme in ("dark","light"):
                ch.evaluate("theme=>window.changeTheme(theme)",theme)
                expect(view.locator("html")).to_have_attribute("data-theme",theme)
                path=shotdir/f"{key}-{theme}.png"
                view.locator("main").screenshot(path=str(path))
                captures.append(path.name)
            view.get_by_role("button",name="Refresh this view").tap()
            expect(view.locator("#status")).to_have_text("Saved snapshot · not a live stream",timeout=30000)
            assert ch.evaluate("window.reads")==[["chronicle_summary",key]]
            assert mcp(fresh,"show_life_card",{})==preview_state
            assert mcp(desktop,"show_life_card",{})==read
            ch.close()
        assert len(captures)==8
        (shotdir/"manifest.json").write_text(json.dumps({"fixture":"synthetic restored seed 42; no live player","revision":3,"captures":captures,"host":"local sandboxed synthetic MCP host running real Chromium","resource_sha256":hashlib.sha256(html.encode()).hexdigest()},indent=2))
        print("REAL CHROMIUM LIVING CHRONICLE PASS: four separate 320/390px cards, dark and light, exact committed data, 8 screenshots, one current-view refresh, no save changes.",flush=True)
        fresh.close();desktop.close()
        print("REAL BROWSER CONTINUITY PASS: two contexts same identity, actual MCP text read, separate synthetic owner, checksum export, exact restore; no mutation of the original.",flush=True)
        assert not errors,errors
        print("REAL CHROMIUM PASS: mobile layout, minimum touch targets, one-tap start, bounded guide, cancel no write, explicit year, reload same revision and recorded evidence.",flush=True)
        context.close();browser.close()


if __name__ == "__main__":
    main()
