"""Inspect the offline graph experiment at desktop and mobile widths."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf815").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    for width in (1160, 390):
        page = browser.new_page(viewport={"width": width, "height": 920})
        errors = []
        page.on("pageerror", lambda e, sink=errors: sink.append(str(e)))
        page.goto((root / "index.html").as_uri())
        page.set_default_timeout(4000)
        count = page.locator("#case option").count()
        assert count == 144
        page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
        page.screenshot(path=root / f"view-{width}.png", full_page=True)
        assert "Верхние перемычки" in page.locator("#steps").inner_text()
        for link in page.locator("nav button").all():
            link.click()
            assert link.get_attribute("class") == "on"
        assert page.locator("#method").input_value() == "staged"
        page.select_option("#edge", "size")
        assert page.locator("#map line").count() > 0
        assert page.locator("#method option").count() == 6
        assert page.locator("#results tr").count() == 6
        checked = page.evaluate("""
        async () => {
          const cases=document.querySelector('#case'), methods=document.querySelector('#method');
          let n=0;
          for(const c of cases.options){
            cases.value=c.value;
            for(const m of methods.options){
              methods.value=m.value;
              methods.dispatchEvent(new Event('change'));
              const images=Array.from(document.querySelectorAll('article img'));
              await Promise.all(images.map(img=>img.decode()));
              if(images.length!==2 || document.querySelectorAll('#steps li').length>4
                || !document.querySelector('#map circle')
                || document.documentElement.scrollWidth>innerWidth)
                throw new Error(c.value+'/'+m.value);
              n++;
            }
          }
          return n;
        }""")
        assert checked == count * 6
        assert not errors, errors
        page.close()
    browser.close()
print("GF8.15 browser OK", count)
