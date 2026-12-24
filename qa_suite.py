"""K-Shop: python qa_suite.py. Use a fresh process and a temporary database."""
import logging
import os
import platform
import threading
import unittest
from importlib.metadata import version

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
from check_practice import account
from test_shop import app, client


class Server(unittest.TestCase):
    def test_01_short_password(self):
        post = client()
        post("signup", 400, name="Тест", email="short@example.org", password="1234567")
        self.assertIsNone(post("state")["user"])

    def test_02_min_password(self):
        post = client()
        state = post("signup", name="Тест", email="min@example.org", password="12345678")
        self.assertEqual(state["user"]["name"], "Тест")

    def test_03_duplicate(self):
        account("duplicate")
        client()("signup", 400, name="Тест", email="DUPLICATE@example.org", password="demo-1234")

    def test_04_email(self):
        client()("signup", 400, name="Тест", email="test", password="demo-1234")

    def test_05_guest(self):
        post = client()
        post("cart", id=2, delta=1)
        post("checkout", 400, summary="2x1")
        self.assertEqual(post("state")["cart"][0]["qty"], 1)

    def test_06_remove_last(self):
        post = client()
        post("cart", id=1, delta=1)
        self.assertEqual(post("cart", id=1, delta=-1)["cart"], [])

    def test_07_limit(self):
        post = client()
        for _ in range(99):
            post("cart", id=2, delta=1)
        post("cart", 400, id=2, delta=1)
        self.assertEqual(post("state")["cart"][0]["qty"], 99)

    def test_08_order(self):
        post = account("order")
        for i in (1, 3):
            post("cart", id=i, delta=1)
        state = post("checkout", summary="1x1,3x1")
        self.assertEqual(state["orders"][0]["total"], 6280)
        self.assertEqual(state["cart"], [])

    def test_09_empty(self):
        post = account("empty")
        post("checkout", 400, summary="")
        self.assertEqual(post("state")["orders"], [])

    def test_10_price(self):
        post = account("price")
        for price in ("0", "10000000"):
            post("add", 400, title="Пенал", price=price, category="Школа")
        self.assertEqual(len(post("state")["products"]), 3)

    def test_11_history(self):
        post = account("old")
        pid = post("add", title="Чашка", price="50", category="Посуда")["products"][-1]["id"]
        post("cart", id=pid, delta=1)
        post("checkout", summary=f"{pid}x1")
        state = post("remove", id=pid)
        self.assertNotIn(pid, [p["id"] for p in state["products"]])
        self.assertEqual(state["orders"][0]["items"][0]["title"], "Чашка")
        self.assertEqual(state["orders"][0]["total"], 50)

    def test_12_merge(self):
        post = account("merge")
        post("cart", id=1, delta=1)
        post("logout")
        post("cart", id=1, delta=1)
        state = post("login", email="merge@example.org", password="demo-1234")
        self.assertEqual([x["qty"] for x in state["cart"]], [2])


    def test_21_exact_limit(self):
        post = account("exact")
        for _ in range(98):
            post("cart", id=2, delta=1)
        post("logout")
        post("cart", id=2, delta=1)
        state = post("login", email="exact@example.org", password="demo-1234")
        self.assertEqual(state["cart"][0]["qty"], 99)
        self.assertEqual(state["limited"], [])


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        cls.http = make_server("127.0.0.1", 0, app)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.http.server_close)
        cls.addClassCleanup(cls.http.shutdown)
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = engine.chromium.launch(executable_path=os.getenv("KSHOP_CHROME"))
        cls.addClassCleanup(cls.browser.close)
        print("Chromium", cls.browser.version, flush=True)

    def setUp(self):
        self.p = self.browser.new_page(viewport={"width": 1280, "height": 900})
        self.addCleanup(self.p.close)
        self.p.set_default_timeout(5000)
        self.p.goto(f"http://127.0.0.1:{self.http.server_port}/")
        self.p.wait_for_selector("article")

    def titles(self):
        return self.p.locator("article h3").all_text_contents()

    def test_13_catalog(self):
        self.assertEqual(len(self.titles()), 3)
        self.assertTrue(self.p.locator("article img").evaluate_all(
            "(imgs) => imgs.length === 3 && imgs.every(img => img.naturalWidth > 0)"))

    def test_14_search(self):
        self.p.fill("#query", "  НоУтБуК  ")
        self.assertEqual(self.titles(), ["Рюкзак Urban"])

    def test_15_filter(self):
        self.p.get_by_role("button", name="Посуда").click()
        self.assertEqual(self.titles(), ["Кружка «Код»"])

    def test_16_sort(self):
        self.p.select_option("#sort", "1")
        self.assertEqual(self.titles(), ["Кружка «Код»", "Рюкзак Urban", "Наушники AirSound"])

    def test_17_reset(self):
        self.p.fill("#query", "трактор")
        self.assertEqual(self.titles(), [])
        self.p.click('[data-act="reset"]')
        self.assertEqual(len(self.titles()), 3)

    def test_18_mobile(self):
        self.p.set_viewport_size({"width": 375, "height": 812})
        self.p.click('article [data-act="buy"][data-id="2"]')
        self.p.wait_for_selector('#count:text-is("1")')
        self.p.click('nav [data-act="basket"]')
        self.assertIn("590", self.p.inner_text("dialog .price"))
        self.assertTrue(self.p.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_19_limit_notice(self):
        post = account("full")
        for _ in range(99):
            post("cart", id=2, delta=1)
        p = self.p
        p.click('article [data-act="buy"][data-id="2"]')
        p.wait_for_selector('#count:text-is("1")')
        p.click('nav [data-act="basket"]')
        p.click('[data-act="checkout"]')
        p.fill('[name="email"]', "full@example.org")
        p.fill('[name="password"]', "demo-1234")
        p.click("form button")
        p.wait_for_selector('dialog [data-act="plus"]')
        p.locator("dialog").screenshot(path="fixed-01.png")
        self.assertEqual(p.inner_text("#count"), "99")
        self.assertRegex(p.inner_text("dialog"), "(?i)лимит|не более|максимум|огранич|превыш|сокращ|уменьш")

    def test_20_duplicate_filter(self):
        post = account("filter")
        state = post("add", title="Пенал", category="Все товары", price="150")
        pid = state["products"][-1]["id"]
        self.addCleanup(post, "remove", id=pid)
        self.p.reload()
        self.p.wait_for_selector('article:has-text("Пенал")')
        buttons = self.p.get_by_role("button", name="Все товары", exact=True)
        buttons.last.click()
        self.p.screenshot(path="fixed-02.png")
        print("All products buttons:", buttons.count(), "visible:", self.titles(), flush=True)
        self.assertEqual(buttons.count(), 1)
        self.assertEqual(len(self.titles()), 4)
        self.p.get_by_role("button", name="Категория «Все товары»", exact=True).click()
        self.assertEqual(self.titles(), ["Пенал"])


if __name__ == "__main__":
    print(platform.system(), platform.python_version(), "Flask", version("flask"),
          "Playwright", version("playwright"), flush=True)
    unittest.main(verbosity=2)
