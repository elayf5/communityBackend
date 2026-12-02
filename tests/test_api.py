from .conftest import ADMIN, DANA, NOA, order_body, product_body


def stock_of(client, product_id):
    products = client.get("/admin/products", headers=ADMIN).json()
    return next(p for p in products if p["id"] == product_id)["stock_quantity"]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_menu_shows_only_available_products(client, category, product):
    hidden = product_body(category["id"], name_en="Hidden", is_available=False)
    assert client.post("/admin/products", json=hidden, headers=ADMIN).status_code == 201

    menu = client.get("/products").json()
    assert [p["name_en"] for p in menu] == ["Assam Black"]
    assert menu[0]["price"] == 42.0  # a JSON number, not a string
    assert client.get(f"/products/{product['id']}").status_code == 200


def test_menu_filters(client, category, product):
    other = product_body(category["id"], name_en="Dragon Well", origin_country="China", type="green")
    client.post("/admin/products", json=other, headers=ADMIN)
    assert len(client.get("/products", params={"origin": "China"}).json()) == 1
    assert len(client.get("/products", params={"type": "black"}).json()) == 1
    assert len(client.get("/products", params={"q": "dragon"}).json()) == 1
    assert len(client.get("/products", params={"category": "tea"}).json()) == 2


def test_authentication_required(client, product):
    assert client.post("/orders", json=order_body(product["id"])).status_code == 401
    assert client.get("/me").status_code == 401


def test_customer_cannot_use_admin_endpoints(client, category):
    assert client.get("/admin/orders", headers=DANA).status_code == 403
    r = client.post("/admin/products", json=product_body(category["id"]), headers=DANA)
    assert r.status_code == 403


def test_order_flow(client, product):
    r = client.post("/orders", json=order_body(product["id"], 2), headers=DANA)
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["total"] == 84.0
    assert order["status"] == "pending"
    assert order["items"][0]["unit_price"] == 42.0
    assert stock_of(client, product["id"]) == 8

    mine = client.get("/orders/me", headers=DANA).json()
    assert [o["id"] for o in mine] == [order["id"]]

    admin_orders = client.get("/admin/orders", headers=ADMIN).json()
    assert admin_orders[0]["user"]["email"] == "dana@communitea.local"


def test_customers_cannot_see_each_others_orders(client, product):
    order = client.post("/orders", json=order_body(product["id"]), headers=DANA).json()
    assert client.get("/orders/me", headers=NOA).json() == []
    assert client.get(f"/orders/me/{order['id']}", headers=NOA).status_code == 404


def test_cannot_order_more_than_stock(client, product):
    r = client.post("/orders", json=order_body(product["id"], 11), headers=DANA)
    assert r.status_code == 409
    assert r.json()["detail"]["items"][0]["reason"] == "insufficient_stock"
    assert stock_of(client, product["id"]) == 10


def test_server_ignores_client_prices(client, product):
    body = order_body(product["id"], 1)
    body["items"][0]["unit_price"] = 0.01
    body["total"] = 0.01
    order = client.post("/orders", json=body, headers=DANA).json()
    assert order["total"] == 42.0


def test_cancel_restores_stock(client, product):
    order = client.post("/orders", json=order_body(product["id"], 3), headers=DANA).json()
    assert stock_of(client, product["id"]) == 7
    r = client.post(f"/orders/me/{order['id']}/cancel", headers=DANA)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert stock_of(client, product["id"]) == 10


def test_admin_status_transitions(client, product):
    order = client.post("/orders", json=order_body(product["id"]), headers=DANA).json()
    url = f"/admin/orders/{order['id']}/status"
    assert client.patch(url, json={"status": "shipped"}, headers=ADMIN).status_code == 409
    r = client.patch(url, json={"status": "confirmed"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    # customer can no longer cancel once the order is confirmed
    assert client.post(f"/orders/me/{order['id']}/cancel", headers=DANA).status_code == 409


def test_admin_deletes_product_keeps_order_history(client, product):
    order = client.post("/orders", json=order_body(product["id"]), headers=DANA).json()
    assert client.delete(f"/admin/products/{product['id']}", headers=ADMIN).status_code == 204
    again = client.get(f"/orders/me/{order['id']}", headers=DANA).json()
    assert again["items"][0]["product_name_en"] == "Assam Black"


def test_favorites_and_recommendations(client, category, product):
    other = product_body(category["id"], name_en="Darjeeling", region="Darjeeling")
    other_id = client.post("/admin/products", json=other, headers=ADMIN).json()["id"]
    china = product_body(category["id"], name_en="Dragon Well", origin_country="China", type="green")
    client.post("/admin/products", json=china, headers=ADMIN)

    assert client.post("/me/favorites", json={"product_id": product["id"]}, headers=DANA).status_code == 204
    favorites = client.get("/me/favorites", headers=DANA).json()
    assert [p["id"] for p in favorites] == [product["id"]]

    recommended = client.get("/me/recommendations", headers=DANA).json()
    assert product["id"] not in [p["id"] for p in recommended]
    assert recommended[0]["id"] == other_id  # same origin and type as the favorite

    assert client.delete(f"/me/favorites/{product['id']}", headers=DANA).status_code == 204
    assert client.get("/me/favorites", headers=DANA).json() == []


def test_update_profile(client):
    r = client.put("/me", json={"preferred_language": "he", "preferred_origin": "China"}, headers=DANA)
    assert r.status_code == 200
    assert r.json()["preferred_language"] == "he"
    r = client.put("/me", json={"preferred_origin": None}, headers=DANA)
    assert r.json()["preferred_origin"] is None
    assert client.put("/me", json={"preferred_language": "fr"}, headers=DANA).status_code == 422


def test_category_with_products_cannot_be_deleted(client, category, product):
    r = client.delete(f"/admin/categories/{category['id']}", headers=ADMIN)
    assert r.status_code == 409


def test_dashboard_and_customers(client, product):
    client.post("/orders", json=order_body(product["id"]), headers=DANA)
    dash = client.get("/admin/dashboard", headers=ADMIN).json()
    assert dash["pending_orders"] == 1
    assert dash["revenue_total"] == 84.0
    customers = client.get("/admin/customers", headers=ADMIN).json()
    assert customers[0]["email"] == "dana@communitea.local"
    assert customers[0]["order_count"] == 1


def test_presign_in_dev_mode(client):
    r = client.post("/admin/uploads/presign", json={"content_type": "image/png"}, headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["key"].startswith("products/")
