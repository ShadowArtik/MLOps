"""Тести REST API. Запускаються в CI (GitHub Actions) перед збиранням Docker-образу.

    py -3.12 -m pytest api/tests -v
"""
import importlib
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[1]
DATA_CSV = API_DIR.parent / "data" / "expenses.csv"
sys.path.insert(0, str(API_DIR))


@pytest.fixture(scope="session")
def client(tmp_path_factory) -> TestClient:
    """Навчає модель у тимчасову папку і запускає застосунок з нею."""
    import train

    model_path = tmp_path_factory.mktemp("model") / "model.pkl"
    train.train(DATA_CSV, model_path)
    os.environ["MODEL_PATH"] = str(model_path)
    app_module = importlib.import_module("app")
    return TestClient(app_module.app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "UP"}


def test_info_lists_all_categories(client):
    info = client.get("/info").json()
    assert info["classes"] == ["ENTERTAINMENT", "FOOD", "HEALTH", "OTHER", "TRANSPORT"]


@pytest.mark.parametrize("text, expected", [
    ("Кава з круасаном", "FOOD"),
    ("Таксі до вокзалу", "TRANSPORT"),
    ("Квитки на концерт", "ENTERTAINMENT"),
    ("Сироп від кашлю", "HEALTH"),
    ("Оплата за інтернет", "OTHER"),
])
def test_predict_one(client, text, expected):
    response = client.get("/predict", params={"text": text})
    assert response.status_code == 200
    assert response.json()["category"] == expected


def test_predict_many(client):
    response = client.post("/predict", json={"descriptions": ["Проїзний на метро", "Продукти в Сільпо"]})
    assert response.status_code == 200
    assert [p["category"] for p in response.json()] == ["TRANSPORT", "FOOD"]


@pytest.mark.parametrize("call", [
    lambda c: c.get("/predict", params={"text": ""}),
    lambda c: c.post("/predict", json={"descriptions": []}),
    lambda c: c.post("/predict", json={"descriptions": [""]}),
])
def test_invalid_input_returns_422(client, call):
    assert call(client).status_code == 422
