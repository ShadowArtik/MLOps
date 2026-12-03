"""ML Ops pipeline Kubeflow: класифікація витрат за описом.

Кроки пайплайна:
  1. load_data      – завантажує CSV з витратами (опис, сума, категорія);
  2. split_data     – ділить дані на навчальну та тестову вибірки;
  3. train_model    – навчає модель TF-IDF (символьні n-грами) + логістична регресія;
  4. evaluate_model – рахує accuracy / F1 і матрицю помилок на тестовій вибірці;
  5. predict        – якщо accuracy >= min_accuracy, передбачає категорії для нових описів.

Компіляція в YAML (цей файл завантажується в Kubeflow вручну; CI компілює його і зберігає як артефакт):
    py -3.12 pipeline/expense_pipeline.py
"""
import locale
import os
from pathlib import Path

from kfp import compiler, dsl
from kfp.dsl import ClassificationMetrics, Dataset, Input, Metrics, Model, Output

BASE_IMAGE = "python:3.12-slim"
PACKAGES = ["pandas==2.2.3", "scikit-learn==1.6.1"]

DATA_URL = "https://raw.githubusercontent.com/ShadowArtik/MLOps/main/data/expenses.csv"
SAMPLE_TEXTS = [
    "Кава з круасаном",
    "Таксі до вокзалу",
    "Квитки на концерт",
    "Сироп від кашлю",
    "Оплата за інтернет",
    "Продукти в Сільпо",
    "Абонемент у басейн",
    "Проїзний на метро",
]


@dsl.component(base_image=BASE_IMAGE, packages_to_install=PACKAGES)
def load_data(data_url: str, dataset: Output[Dataset]):
    """Завантажує CSV за URL (або з локального шляху) і перевіряє його структуру."""
    import urllib.request

    import pandas as pd

    if data_url.startswith(("http://", "https://")):
        urllib.request.urlretrieve(data_url, dataset.path)
    else:
        with open(data_url, "rb") as src, open(dataset.path, "wb") as dst:
            dst.write(src.read())

    df = pd.read_csv(dataset.path)
    missing = {"description", "category"} - set(df.columns)
    if missing:
        raise ValueError(f"У датасеті немає колонок: {missing}")
    df = df.dropna(subset=["description", "category"])
    # Однакові описи (без урахування регістру) лишаємо один раз, щоб тестова вибірка
    # не містила фраз, які модель уже бачила під час навчання.
    df = df[~df["description"].str.lower().duplicated()]
    df.to_csv(dataset.path, index=False)

    dataset.metadata["rows"] = len(df)
    print(f"Завантажено {len(df)} рядків з {data_url}")
    print(df["category"].value_counts().to_string())


@dsl.component(base_image=BASE_IMAGE, packages_to_install=PACKAGES)
def split_data(
    dataset: Input[Dataset],
    test_size: float,
    seed: int,
    train: Output[Dataset],
    test: Output[Dataset],
):
    """Стратифікований поділ на train/test, щоб усі категорії були в обох вибірках."""
    import pandas as pd
    from sklearn.model_selection import train_test_split

    df = pd.read_csv(dataset.path)
    train_df, test_df = train_test_split(
        df, test_size=test_size, random_state=seed, stratify=df["category"]
    )
    train_df.to_csv(train.path, index=False)
    test_df.to_csv(test.path, index=False)
    train.metadata["rows"] = len(train_df)
    test.metadata["rows"] = len(test_df)
    print(f"Train: {len(train_df)} рядків, test: {len(test_df)} рядків")


@dsl.component(base_image=BASE_IMAGE, packages_to_install=PACKAGES)
def train_model(train: Input[Dataset], c: float, model: Output[Model]):
    """TF-IDF по символьних n-грамах (стійкий до відмінків) + логістична регресія."""
    import pickle

    import pandas as pd
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    df = pd.read_csv(train.path)
    clf = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)),
        ("logreg", LogisticRegression(C=c, max_iter=1000)),
    ])
    clf.fit(df["description"], df["category"])

    with open(model.path, "wb") as f:
        pickle.dump(clf, f)
    model.metadata["framework"] = "scikit-learn"
    model.metadata["classes"] = list(clf.classes_)
    print(f"Модель навчена на {len(df)} прикладах, класи: {list(clf.classes_)}")


@dsl.component(base_image=BASE_IMAGE, packages_to_install=PACKAGES)
def evaluate_model(
    model: Input[Model],
    test: Input[Dataset],
    metrics: Output[Metrics],
    confusion: Output[ClassificationMetrics],
) -> float:
    """Оцінює модель на тестовій вибірці; повертає accuracy для умовного кроку."""
    import pickle

    import pandas as pd
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

    with open(model.path, "rb") as f:
        clf = pickle.load(f)
    df = pd.read_csv(test.path)
    y_true = df["category"]
    y_pred = clf.predict(df["description"])

    accuracy = float(accuracy_score(y_true, y_pred))
    f1 = float(f1_score(y_true, y_pred, average="macro"))
    metrics.log_metric("accuracy", round(accuracy, 4))
    metrics.log_metric("f1_macro", round(f1, 4))

    labels = list(clf.classes_)
    confusion.log_confusion_matrix(labels, confusion_matrix(y_true, y_pred, labels=labels).tolist())

    print(classification_report(y_true, y_pred))
    print(f"accuracy = {accuracy:.4f}, f1_macro = {f1:.4f}")
    return accuracy


@dsl.component(base_image=BASE_IMAGE, packages_to_install=PACKAGES)
def predict(model: Input[Model], texts: list, predictions: Output[Dataset]):
    """Prediction: категорія та впевненість моделі для кожного нового опису."""
    import pickle

    import pandas as pd

    with open(model.path, "rb") as f:
        clf = pickle.load(f)
    proba = clf.predict_proba(texts)
    result = pd.DataFrame({
        "description": texts,
        "category": clf.classes_[proba.argmax(axis=1)],
        "confidence": proba.max(axis=1).round(3),
    })
    result.to_csv(predictions.path, index=False)
    print(result.to_string(index=False))


@dsl.pipeline(
    name="expense-category-pipeline",
    description="Навчання та prediction категорії витрати за її описом (Expense Tracker).",
)
def expense_pipeline(
    data_url: str = DATA_URL,
    test_size: float = 0.25,
    seed: int = 42,
    c: float = 5.0,
    min_accuracy: float = 0.8,
    texts: list = SAMPLE_TEXTS,
    git_sha: str = "local",
):
    data_task = load_data(data_url=data_url)
    split_task = split_data(dataset=data_task.outputs["dataset"], test_size=test_size, seed=seed)
    train_task = train_model(train=split_task.outputs["train"], c=c)
    eval_task = evaluate_model(model=train_task.outputs["model"], test=split_task.outputs["test"])

    with dsl.If(eval_task.outputs["Output"] >= min_accuracy, name="accuracy-ok"):
        predict(model=train_task.outputs["model"], texts=texts)


def compile_pipeline(output: Path) -> Path:
    """Компілює пайплайн; GIT_SHA з CI записується як значення за замовчуванням параметра git_sha."""
    output.parent.mkdir(parents=True, exist_ok=True)
    git_sha = os.environ.get("GIT_SHA", "local")
    compiler.Compiler().compile(
        pipeline_func=expense_pipeline,
        package_path=str(output),
        pipeline_parameters={"git_sha": git_sha},
    )
    # kfp пише файл у системному кодуванні: на Windows це cp1251, і кирилиця псується.
    # Перекодовуємо в UTF-8 (на Linux файл уже в UTF-8, тоді нічого не змінюється).
    text = output.read_text(encoding=locale.getpreferredencoding(False))
    output.write_text(text, encoding="utf-8")
    return output


if __name__ == "__main__":
    path = compile_pipeline(Path(__file__).resolve().parent.parent / "deploy" / "expense-pipeline.yaml")
    print(f"Пайплайн скомпільовано: {path}")
