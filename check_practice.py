"""Запуск из папки K-Shop: python check_practice.py -v"""
import unittest
from test_shop import client  # test_shop создаёт отдельную временную базу


def account(label):
    post = client()
    post("signup", name="Демо", email=f"{label}@example.org", password="demo-1234")
    return post


class Practice(unittest.TestCase):
    def test_1_order(self):
        post = account("order")
        post("cart", id=1, delta=1)
        post("cart", id=3, delta=1)
        result = post("checkout", summary="1x1,3x1")
        self.assertEqual(result["cart"], [])
        self.assertEqual(result["orders"][0]["total"], 6280)
        self.assertEqual(len(result["orders"][0]["items"]), 2)

    def test_2_bad_email(self):
        post = client()
        post("signup", 400, name="Демо", email="test", password="demo-1234")
        self.assertIsNone(post("state")["user"])

    def test_3_quantity(self):
        post = client()
        for _ in range(99):
            result = post("cart", id=2, delta=1)
        self.assertEqual(result["cart"][0]["qty"], 99)
        post("cart", 400, id=2, delta=1)
        self.assertEqual(post("state")["cart"][0]["qty"], 99)

    def test_4_merge(self):
        post = account("merge")
        post("cart", id=1, delta=1)
        post("logout")
        post("cart", id=1, delta=1)
        result = post("login", email="merge@example.org", password="demo-1234")
        self.assertEqual([x["qty"] for x in result["cart"]], [2])

    def test_5_history(self):
        seller, buyer = account("seller"), account("buyer")
        item = seller("add", title="Чашка", category="Посуда", price="50")["products"][-1]
        pid = item["id"]
        buyer("remove", 400, id=pid)
        buyer("cart", id=pid, delta=1)
        buyer("checkout", summary=f"{pid}x1")
        buyer("cart", id=pid, delta=1)
        seller("remove", id=pid)
        result = buyer("state")
        self.assertEqual(result["cart"], [])
        self.assertNotIn(pid, [x["id"] for x in result["products"]])
        self.assertEqual(result["orders"][0]["items"][0]["title"], "Чашка")
        self.assertEqual(result["orders"][0]["total"], 50)


if __name__ == "__main__":
    unittest.main()
