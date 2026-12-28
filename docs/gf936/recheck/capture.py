"""Дневные кадры для пилота. Снимки canvas галереи до взаимодействия."""

import base64
import csv
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def capture(url, output, slots):
    output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1280, "height": 960})
        page.set_default_timeout(120000)
        for start in range(0, len(slots), 4):
            group = slots[start : start + 4]
            page.goto(f"{url}/gallery?slots={','.join(group)}")
            for number in group:
                canvas = page.locator(f'canvas[data-slot="{number}"]')
                canvas.scroll_into_view_if_needed()
                page.wait_for_function(
                    """n => {
                    const c = document.querySelector('canvas[data-slot="'+n+'"]');
                    if (c.width < 500) return false;
                    const pixels = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
                    let dark = 0;
                    for(let i=0;i<pixels.length;i+=4) {
                        if(pixels[i+3] && pixels[i]<170 && pixels[i+1]<170) dark++;
                    }
                    return dark > c.width*c.height*0.03;
                    }""",
                    arg=number,
                )
                image = canvas.evaluate("c => c.toDataURL('image/jpeg', 0.94)")
                (output / f"p{number}.jpg").write_bytes(base64.b64decode(image.split(",")[1]))
                print(number, flush=True)
        browser.close()


if __name__ == "__main__":
    with (Path(__file__).parent.parent / "acceptance/pairs.csv").open() as source:
        series = [r["slot"] for r in csv.DictReader(source)]
    capture(sys.argv[1], Path(sys.argv[2]), sys.argv[3:] or series)
