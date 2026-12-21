"""Browser regression against a built --studio25 page with houses.json."""

import json
import os
import unittest
from pathlib import Path


@unittest.skipUnless(os.getenv("GF30_STUDIO"), "set GF30_STUDIO to studio25 index.html")
class Form30(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        driver = sync_playwright().start()
        cls.addClassCleanup(driver.stop)
        browser = driver.chromium.launch(args=["--enable-unsafe-swiftshader"])
        cls.addClassCleanup(browser.close)
        cls.page = browser.new_page(
            device_scale_factor=0.25, viewport={"width": 960, "height": 640}
        )
        cls.page.set_default_timeout(60000)
        cls.page.goto(Path(os.environ["GF30_STUDIO"]).resolve().as_uri())
        cls.page.wait_for_function("() => document.querySelector('#code').value.length > 0")

        cls.samples = cls.page.evaluate("async () => (await import('gf-samples30')).samples30")

    def state(self):
        self.page.wait_for_function("() => !document.querySelector('#save25').disabled")
        self.assertTrue(self.page.locator("#error").is_hidden(), self.page.inner_text("#error"))
        return json.loads(self.page.input_value("#code"))

    def sample(self, index):
        self.page.select_option("#sample30", str(index))
        self.page.click("#open30")
        state = self.state()
        for key, value in self.samples[index][1].items():
            self.assertEqual(state[key], value, key)
        return state

    def save(self):
        with self.page.expect_download() as download:
            self.page.click("#save25")
        return json.loads(download.value.path().read_text())

    def test_upper_editor(self):
        original = self.sample(0)
        page = self.page
        self.assertTrue(page.is_disabled("#floors"))
        self.assertTrue(page.is_disabled("#gableForm"))
        page.fill("#upper", "1 0\n13 0\n13 9\n1 9")
        page.press("#upper", "Tab")
        edited = self.state()["upper"]
        self.assertEqual(edited, [[1, 0], [13, 0], [13, 9], [1, 9]])
        project = self.save()
        self.assertEqual(project["input"]["upper"], edited)
        page.fill("#upper", "0 0\n1 1\n2 2")
        page.press("#upper", "Tab")
        page.wait_for_selector("#error")
        self.assertEqual(self.save()["input"]["upper"], edited)
        page.click("#removeUpper")
        self.assertNotIn("upper", self.state())
        page.click("#addUpper")
        self.assertEqual(self.state()["upper"][0], [0, 0])
        page.set_input_files(
            "#file25",
            {
                "name": "edited.json",
                "mimeType": "application/json",
                "buffer": json.dumps(project).encode(),
            },
        )
        page.wait_for_function("() => document.querySelector('#upper').value.startsWith('1 ')")
        self.assertEqual(self.state()["upper"], edited)
        self.assertNotEqual(original["upper"], edited)

    def test_compound(self):
        self.sample(5)
        page = self.page
        self.assertEqual(page.input_value("#gableForm"), "compound")
        self.assertTrue(page.is_disabled("#addUpper"))
        page.select_option("#roof", "gable")
        self.assertNotIn("gableForm", self.state())
        page.select_option("#gableForm", "compound")
        self.assertEqual(self.state()["roof"], "hip")
        self.assertEqual(self.save()["input"]["gableForm"], "compound")
        self.sample(3)
        self.assertTrue(page.is_disabled("#addUpper"))

    def test_support(self):
        self.page.select_option("#sample30", "support")
        self.page.click("#open30")
        self.assertEqual(self.state()["wings"][0]["roof"], "shed")
        info = self.page.inner_text("#check27")
        for text in (
            "Площадка 1, стена 5",
            "4 из 4",
            "сток до выпуска подтверждён",
            "перепад 1 м",
        ):
            self.assertIn(text, info)
        self.sample(0)
        self.assertTrue(self.page.is_hidden("#check27"))

    def test_functional(self):
        examples = json.loads(Path(__file__).with_name("functional28.json").read_text())
        for name, expected in examples.items():
            with self.subTest(name=name):
                self.page.select_option("#sample30", name)
                self.page.click("#open30")
                state = self.state()
                for key, value in expected.items():
                    self.assertEqual(state[key], value, key)
                yard = self.page.locator("#result25")
                self.assertEqual("warning" in (yard.get_attribute("class") or ""), name == "garage")

    def test_examples(self):
        ids = self.page.locator("#sample30 option").evaluate_all("opts => opts.map(o=>o.value)")
        self.assertEqual([x for x in ids if x.isdigit()], list(map(str, range(len(self.samples)))))
        for index in range(len(self.samples)):
            with self.subTest(index=index):
                original = self.sample(index)
                material = next(
                    m
                    for m in self.page.locator("#material option").evaluate_all(
                        "options => options.map(o => o.value)"
                    )
                    if m != original["material"]
                )
                self.page.select_option("#material", material)
                changed = self.state()
                self.page.fill("#seed", "73")
                self.page.press("#seed", "Tab")
                self.state()
                saved = self.save()["input"]
                self.assertEqual(saved["seed"], 73)
                self.assertEqual(saved["material"], material)
                for key in ("upper", "gableForm", "points", "wings", "roof", "fold"):
                    self.assertEqual(changed.get(key), original.get(key), key)
                    self.assertEqual(saved.get(key), original.get(key), key)


if __name__ == "__main__":
    unittest.main()
