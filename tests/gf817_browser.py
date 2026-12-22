"""Check the self-contained comparison, including every rendered wall."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf817").resolve()
assert (root / "index.html").is_file()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    for width, filename, cases, methods in (
        (1160, "index", 144, 14),
        (390, "index", 144, 14),
        (1160, "confirm", 72, 6),
        (390, "confirm", 72, 6),
    ):
        page = browser.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda exc, sink=errors: sink.append(str(exc)))
        page.goto((root / f"{filename}.html").as_uri())
        assert page.locator("#goal option").count() == cases
        assert page.locator("#method option").count() == methods
        page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
        page.screenshot(path=root / f"{filename}-{width}.png", full_page=True)
        page.locator("#extra summary").click()
        assert page.locator("#extra li").count() > 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#extra summary").click()
        page.set_default_timeout(120000)
        count = page.evaluate("""async () => {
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
        assert count == cases * methods
        print(filename, width, count)
        assert not errors, errors
        page.close()
    browser.close()
print("GF8.17 browser OK")
