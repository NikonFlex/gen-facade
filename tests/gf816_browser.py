"""Smoke and full navigation of the recorded GF8.16 comparison."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf816").resolve()
assert (root / "index.html").is_file()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    for width in (1160, 390):
        page = browser.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda exc, sink=errors: sink.append(str(exc)))
        page.goto((root / "index.html").as_uri())
        page.set_default_timeout(10000)
        assert page.locator("#goal option").count() == 144
        assert page.locator("#method option").count() == 8
        page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
        page.screenshot(path=root / f"view-{width}.png", full_page=True)
        for link in page.locator("nav button").all():
            link.click()
            assert link.get_attribute("aria-pressed") == "true"
        page.locator("#summary button").first.click()
        page.locator("#extra summary").click()
        assert page.locator("#extra li").count() > 0
        page.locator("#extra summary").click()
        count = page.evaluate("""
        async () => {
          const q=s=>document.querySelector(s), goal=q('#goal'), mode=q('#method');
          let n=0;
          for(const o of goal.options){
            goal.value=o.value;
            for(const m of mode.options){
              mode.value=m.value;
              mode.dispatchEvent(new Event('change'));
              for(const w of q('#wall').options){
                q('#wall').value=w.value;
                q('#wall').dispatchEvent(new Event('change'));
                await Promise.all([q('#before'),q('#after')].map(img=>img.decode()));
              }
              if(!q('#wall').options.length||document.querySelectorAll('#steps li').length>4
                || !q('#limits').innerText || document.documentElement.scrollWidth>innerWidth)
                throw new Error(o.value+'/'+m.value);
              n++;
            }
          }
          return n;
        }""")
        assert count == 144 * 8
        assert not errors, errors
        page.close()
    browser.close()
print("GF8.16 browser OK", count)
