kubeca"""Генерує навчальний датасет витрат: опис -> категорія.

Категорії ті самі, що в Expense Tracker з ПЗ1: FOOD, TRANSPORT, ENTERTAINMENT, HEALTH, OTHER.
Опис складається з шаблону та підстановок, тому датасет відтворюваний (фіксований seed).

    py -3.12 data/generate_dataset.py   ->  data/expenses.csv
"""
import csv
import random
from pathlib import Path

SEED = 42
ROWS_PER_CATEGORY = 140

CATEGORIES = {
    "FOOD": {
        "templates": ["{item}", "{item} в {place}", "Купив {item}", "{item} на {when}", "{place}: {item}"],
        "item": ["Продукти", "Кава", "Обід", "Вечеря", "Сніданок", "Піца", "Суші", "Хліб і молоко",
                 "Овочі та фрукти", "Шаурма", "Бургер", "Морозиво", "Чай з тістечком", "Доставка їжі",
                 "Сир і ковбаса", "Кава з друзями", "Бізнес-ланч", "Продукти на тиждень", "Круасан"],
        "place": ["супермаркеті", "АТБ", "Сільпо", "кав'ярні", "ресторані", "їдальні", "McDonald's",
                  "Glovo", "пекарні", "на ринку"],
        "when": ["вихідні", "роботу", "сім'ю", "вечір", "свято"],
    },
    "TRANSPORT": {
        "templates": ["{item}", "{item} до {place}", "Оплата: {item}", "{item} на {when}"],
        "item": ["Таксі", "Uber", "Bolt", "Проїзний", "Метро", "Автобус", "Маршрутка", "Бензин",
                 "Заправка", "Квиток на потяг", "Інтерсіті", "Паркування", "Мийка авто", "Ремонт авто",
                 "Шиномонтаж", "Трамвай", "Квиток на автобус", "Електричка", "Оренда самоката"],
        "place": ["роботи", "аеропорту", "вокзалу", "університету", "дому", "Києва", "Львова", "центру"],
        "when": ["місяць", "тиждень", "поїздку", "вихідні"],
    },
    "ENTERTAINMENT": {
        "templates": ["{item}", "{item} в {place}", "{item} з друзями", "Квитки: {item}"],
        "item": ["Кіно", "Квитки в кіно", "Концерт", "Театр", "Боулінг", "Квест-кімната", "Netflix",
                 "Spotify", "Підписка YouTube Premium", "Гра в Steam", "Більярд", "Караоке", "Аквапарк",
                 "Музей", "Виставка", "Стендап", "Футбольний матч", "Настільні ігри", "Нічний клуб"],
        "place": ["кінотеатрі", "клубі", "центрі", "парку", "ТРЦ", "філармонії", "оперному театрі"],
        "when": [],
    },
    "HEALTH": {
        "templates": ["{item}", "{item} в {place}", "Оплата: {item}", "{item} для {when}"],
        "item": ["Ліки", "Вітаміни", "Аптека", "Візит до лікаря", "Стоматолог", "Аналізи крові",
                 "Окуляри", "Лінзи", "Масаж", "Абонемент у спортзал", "Фітнес", "Басейн",
                 "Медична страховка", "Знеболювальне", "Сироп від кашлю", "УЗД", "Консультація терапевта",
                 "Пластирі та бинти", "Протеїн"],
        "place": ["аптеці", "клініці", "лікарні", "поліклініці", "медцентрі", "спортзалі"],
        "when": ["дитини", "мами", "себе", "бабусі"],
    },
    "OTHER": {
        "templates": ["{item}", "Оплата: {item}", "{item} за {when}", "{item} в {place}"],
        "item": ["Комуналка", "Інтернет", "Мобільний зв'язок", "Оренда квартири", "Подарунок",
                 "Квіти", "Стрижка", "Пральний порошок", "Побутова хімія", "Одяг", "Взуття",
                 "Книги", "Канцелярія", "Ремонт телефону", "Хімчистка", "Благодійність",
                 "Навушники", "Підзарядка повербанку", "Корм для кота"],
        "place": ["магазині", "ТРЦ", "Rozetka", "перукарні", "відділенні банку"],
        "when": ["місяць", "квітень", "листопад", "рік", "день народження"],
    },
}


def make_description(rng: random.Random, spec: dict) -> str:
    templates = [t for t in spec["templates"] if all(spec[k] for k in ("place", "when") if "{" + k + "}" in t)]
    template = rng.choice(templates)
    text = template.format(
        item=rng.choice(spec["item"]),
        place=rng.choice(spec["place"]) if spec["place"] else "",
        when=rng.choice(spec["when"]) if spec["when"] else "",
    )
    if rng.random() < 0.3:
        text = text.lower()
    return text


def main() -> None:
    rng = random.Random(SEED)
    rows = []
    for category, spec in CATEGORIES.items():
        for _ in range(ROWS_PER_CATEGORY):
            amount = round(rng.uniform(20, 3000), 2)
            rows.append((make_description(rng, spec), amount, category))
    rng.shuffle(rows)

    out = Path(__file__).with_name("expenses.csv")
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["description", "amount", "category"])
        writer.writerows(rows)
    print(f"Записано {len(rows)} рядків у {out}")


if __name__ == "__main__":
    main()
