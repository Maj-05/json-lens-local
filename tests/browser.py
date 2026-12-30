"""Optional local smoke test with Python Playwright and system Chromium."""
from pathlib import Path
import json
import shutil
import sys
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    print(browser.version)
    for width in [320, 390, 1440]:
        p = browser.new_page(viewport=dict(width=width, height=850), offline=True,
                             has_touch=width < 500, is_mobile=width < 500)
        p.context.grant_permissions(["clipboard-read", "clipboard-write"])
        p.set_default_timeout(12000)
        issues = []
        allowed = {"http://localhost/"+n for n in ("index.html","app.js","lens.js","style.css")}
        p.on("pageerror", lambda e: issues.append(str(e)))
        p.on("request", lambda r: issues.append(r.url) if r.url.startswith("http") and r.url not in allowed else None)
        root = Path(__file__).resolve().parents[1]
        if "--mock" in sys.argv:
            for name in ["index.html", "app.js", "lens.js", "style.css"]:
                p.route("http://localhost/"+name, lambda route: route.fulfill(path=root/route.request.url.split("/")[-1]))
            p.goto("http://localhost/index.html")
        else:
            p.goto((root/"index.html").as_uri())
        p.click("#example")
        assert p.locator(".row").count() == 5
        p.click("#clear")
        with p.expect_file_chooser() as chooser:
            p.get_by_text("导入", exact=True).first.click()
        chooser.value.set_files(dict(name="a.json", mimeType="application/json",
                                     buffer=b'{"a/b":null}'))
        p.get_by_text("格式化").first.click()
        assert '\n' in p.input_value("#left")
        p.fill("#right", '{\n"x":1,}')
        p.keyboard.press("Control+Enter")
        print(p.locator("aside").last.inner_text())
        assert "第 2 行，第 7 列" in p.locator("aside").last.inner_text()
        p.fill("#right", '{"a/b":"<img src=x>"}')
        p.click("#run")
        assert p.locator("img").count() == 0
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        with p.expect_download() as d:
            p.click("#save")
        assert json.loads(d.value.path().read_text()) == [
            dict(op="type", path="/a~1b", before=None, after="<img src=x>")]
        p.fill("#left", "{}")
        p.fill("#right", '{"":null,"~/":"<img src=x>","__proto__":"secret"}')
        p.click("#run")
        assert not p.locator("img").count()
        p.fill("#path", "/~0~1")
        assert p.locator(".row").count() == 1
        p.select_option("#op", "remove")
        assert p.locator(".row").count() == 0
        full = [dict(op="add", path=k, after=v) for k,v in
                [("/",None),("/__proto__","secret"),("/~0~1","<img src=x>")]]
        for suffix, title, expected in [
            ("Structure","结构",[dict(op=r["op"],path=r["path"]) for r in full]),
            ("","完整",full)
        ]:
            p.click("#copy"+suffix)
            p.get_by_text("已复制"+title+"报告（全部 3 项）", exact=True).wait_for()
            assert json.loads(p.evaluate("navigator.clipboard.readText()")) == expected
            with p.expect_download() as result:
                p.click("#save"+suffix)
            assert json.loads(result.value.path().read_text()) == expected
        p.click("#replay")
        assert "验证通过" in p.inner_text("#verdict")
        assert json.loads(p.text_content("#preview")) == json.loads(p.input_value("#right"))
        assert p.input_value("#left") == "{}" and not p.locator("img").count()
        p.click("#reset")
        assert p.locator(".row").count() == 3
        p.fill("#right","null")
        p.click("#run")
        p.fill("#path",'""')
        assert p.locator(".row").count() == 1
        p.click("#replay")
        assert p.text_content("#preview") == "null"
        before = '{"":[1,2,3,4],"~/":[]}'
        after = '{"":[2],"~/":[0,1],"__proto__":{"x":"<img src=x>"}}'
        p.fill("#left",before)
        assert p.is_hidden("#preview") and p.is_disabled("#replay")
        p.fill("#right",after)
        p.click("#run")
        p.click("#replay")
        assert json.loads(p.text_content("#preview")) == json.loads(after)
        assert p.input_value("#left") == before and p.input_value("#right") == after
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        large = "[" + ",".join(["1e-6"]*15000) + "]"
        p.fill("#left","null")
        p.fill("#right",large)
        p.click("#run")
        p.click("#replay")
        assert "上限" in p.inner_text("#verdict")
        assert p.is_hidden("#preview") and p.text_content("#preview") == ""
        assert p.input_value("#right") == large and p.input_value("#left") == "null"
        print(width, "replay verified")
        p.fill("#left","false")
        p.fill("#left","null")
        assert p.is_disabled("#save") and not p.locator(".row").count()
        p.reload()
        assert p.input_value("#left") == ""
        assert not issues, issues
        p.close()
    browser.close()
