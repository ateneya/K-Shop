"""Run separately with python test_shop.py."""
import os
import tempfile
import unittest

temp = tempfile.TemporaryDirectory()
os.environ["KSHOP_DATA"] = temp.name
from app import app


def client():
    browser = app.test_client()
    browser.get("/")

    def post(action, status=200, **data):
        with browser.session_transaction() as session:
            token = session["csrf"]
        result = browser.post("/api/" + action, data=data, headers={"X-CSRF": token})
        assert result.status_code == status, result.get_data()
        return result.json
    return post


class ShopTests(unittest.TestCase):
    def test_orders(self):
        a, b = client(), client()
        credentials = dict(name="Аня", email="a@example.org", password="sample-pass")
        a("cart", id=1, delta=1)
        a("checkout", 400, summary="1x1")
        a("signup", **credentials)
        b("signup", 400, **credentials)
        b("signup", **dict(credentials, email="b@example.org"))
        self.assertEqual(b("state")["cart"], [])
        a("logout")
        a("cart", id=1, delta=1)
        a("login", 400, **dict(credentials, password="wrong-password"))
        self.assertEqual(a("login", **credentials)["cart"][0]["qty"], 2)
        a("checkout", 400, summary="1x1")
        result = a("checkout", summary="1x2", total=1)
        self.assertEqual(result["cart"], [])
        self.assertEqual(result["orders"][0]["total"], 6980)
        self.assertEqual(b("state")["orders"], [])
        a("checkout", 400, summary="1x2")
        item = a("add", title="Товар", price="50", category="Тест")["products"][-1]
        b("remove", 400, id=item["id"])
        a("remove", id=item["id"])

    def test_no_session(self):
        self.assertEqual(app.test_client().post("/api/cart").status_code, 403)


if __name__ == "__main__":
    unittest.main()
