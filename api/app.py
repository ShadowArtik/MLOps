"""REST API для prediction категорії витрати за її описом.

    GET  /health                    стан застосунку (для liveness/readiness probe Kubernetes)
    GET  /info                      версія, ім'я пода, класи моделі, поріг впевненості
    GET  /predict?text=Таксі        prediction для одного опису
    POST /predict                   prediction для списку описів: {"descriptions": ["...", "..."]}

Налаштування через змінні оточення (у Kubernetes їх задає ConfigMap):
    MODEL_PATH            шлях до файлу моделі (за замовчуванням model/model.pkl)
    CONFIDENCE_THRESHOLD  нижче цієї впевненості відповідь позначається як low_confidence
    APP_VERSION           версія образу (CI записує сюди хеш коміту)

Локальний запуск:
    py -3.12 -m uvicorn app:app --app-dir api --port 8000
"""
import os
import pickle
import socket
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

MODEL_PATH = Path(os.environ.get("MODEL_PATH", Path(__file__).parent / "model" / "model.pkl"))
CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.5"))
APP_VERSION = os.environ.get("APP_VERSION", "local")

with MODEL_PATH.open("rb") as f:
    model = pickle.load(f)

app = FastAPI(title="Expense category API", version=APP_VERSION)

Description = Annotated[str, Field(min_length=1, max_length=200)]


class PredictRequest(BaseModel):
    descriptions: list[Description] = Field(min_length=1, max_length=100)


class Prediction(BaseModel):
    description: str
    category: str
    confidence: float
    low_confidence: bool


def predict_many(texts: list[str]) -> list[Prediction]:
    proba = model.predict_proba(texts)
    result = []
    for text, row in zip(texts, proba):
        confidence = round(float(row.max()), 3)
        result.append(Prediction(
            description=text,
            category=str(model.classes_[row.argmax()]),
            confidence=confidence,
            low_confidence=confidence < CONFIDENCE_THRESHOLD,
        ))
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "UP"}


@app.get("/info")
def info() -> dict:
    return {
        "app": "expense-category-api",
        "version": APP_VERSION,
        "hostname": socket.gethostname(),
        "classes": [str(c) for c in model.classes_],
        "confidence_threshold": CONFIDENCE_THRESHOLD,
    }


@app.get("/predict")
def predict_one(text: Annotated[str, Query(min_length=1, max_length=200)]) -> Prediction:
    return predict_many([text])[0]


@app.post("/predict")
def predict(request: PredictRequest) -> list[Prediction]:
    return predict_many(request.descriptions)
