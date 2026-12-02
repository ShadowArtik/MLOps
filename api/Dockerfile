    # Docker-образ REST API для prediction категорії витрати.
# Контекст збирання — корінь репозиторію (потрібен data/expenses.csv):
#     docker build -f api/Dockerfile -t expense-api:local .
#     docker run --rm -p 8000:8000 expense-api:local
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Залежності окремим шаром: якщо змінився лише код, цей шар береться з кешу
COPY api/requirements.txt .
RUN pip install -r requirements.txt

# Навчання моделі під час збирання образу
COPY api/train.py .
COPY data/expenses.csv data/
RUN python train.py data/expenses.csv model/model.pkl

COPY api/app.py .

# Запуск не від root
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER 10001

# Версія образу (CI передає хеш коміту через --build-arg), її показує /info.
# Стоїть наприкінці, щоб зміна версії не скидала кеш попередніх шарів
ARG APP_VERSION=local
ENV APP_VERSION=${APP_VERSION}

EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
