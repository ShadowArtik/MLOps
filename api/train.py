"""Навчання моделі для REST API.

Алгоритм той самий, що в кроці train_model пайплайна Kubeflow (pipeline/expense_pipeline.py):
TF-IDF по символьних n-грамах + логістична регресія. Модель навчається під час збирання
Docker-образу і зберігається у файл, який API завантажує під час старту.

    py -3.12 api/train.py data/expenses.csv api/model/model.pkl
"""
import pickle
import sys
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


def build_model(c: float = 5.0) -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)),
        ("logreg", LogisticRegression(C=c, max_iter=1000)),
    ])


def train(csv_path: Path, model_path: Path, c: float = 5.0) -> Pipeline:
    df = pd.read_csv(csv_path).dropna(subset=["description", "category"])
    df = df[~df["description"].str.lower().duplicated()]
    model = build_model(c).fit(df["description"], df["category"])

    model_path.parent.mkdir(parents=True, exist_ok=True)
    with model_path.open("wb") as f:
        pickle.dump(model, f)
    print(f"Модель навчена на {len(df)} прикладах, класи: {list(model.classes_)} -> {model_path}")
    return model


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Використання: train.py <expenses.csv> <model.pkl>")
    train(Path(sys.argv[1]), Path(sys.argv[2]))
