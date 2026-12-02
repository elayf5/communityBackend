import os

# Must be set before the app is imported.
os.environ["ENV"] = "test"
os.environ["AUTH_MODE"] = "dev"
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app

ADMIN = {"Authorization": "Bearer dev-admin"}
DANA = {"Authorization": "Bearer dev-dana"}
NOA = {"Authorization": "Bearer dev-noa"}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def category(client):
    r = client.post(
        "/admin/categories",
        json={"slug": "tea", "name_en": "Tea", "name_he": "תה"},
        headers=ADMIN,
    )
    assert r.status_code == 201, r.text
    return r.json()


def product_body(category_id, **overrides):
    body = {
        "category_id": category_id,
        "origin_country": "India",
        "region": "Assam",
        "type": "black",
        "name_en": "Assam Black",
        "name_he": "אסאם שחור",
        "caffeine_level": "high",
        "price": 42.0,
        "size_label": "100g",
        "stock_quantity": 10,
    }
    body.update(overrides)
    return body


@pytest.fixture
def product(client, category):
    r = client.post("/admin/products", json=product_body(category["id"]), headers=ADMIN)
    assert r.status_code == 201, r.text
    return r.json()


def order_body(product_id, quantity=2):
    return {
        "delivery_name": "Dana Levi",
        "phone": "0501234567",
        "delivery_address": "1 Herzl St, Tel Aviv",
        "notes": "",
        "items": [{"product_id": product_id, "quantity": quantity}],
    }
