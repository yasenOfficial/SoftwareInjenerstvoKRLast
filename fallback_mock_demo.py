"""
Fallback демонстрация с:
  - Prometheus Counter за брой задействания на fallback
  - HTTP ендпоинт /metrics (порт 8000)
  - JSON логове при всеки fallback
"""

import logging
import time
import requests

import json_log_formatter
from prometheus_client import Counter, start_http_server


# ──────────────────────────────────────────────
# JSON логване
# ──────────────────────────────────────────────

formatter = json_log_formatter.JSONFormatter()

json_handler = logging.StreamHandler()
json_handler.setFormatter(formatter)

log = logging.getLogger("fallback")
log.setLevel(logging.INFO)
log.addHandler(json_handler)


# ──────────────────────────────────────────────
# Prometheus метрики
# ──────────────────────────────────────────────

FALLBACK_COUNTER = Counter(
    "fallback_triggered_total",
    "Брой пъти, в които основният бекенд се е провалил и е задействан fallback",
    ["from_backend", "to_backend"],
)

REQUEST_COUNTER = Counter(
    "backend_requests_total",
    "Общ брой заявки към всеки бекенд",
    ["backend", "status"],   # status: success | failure
)


# ──────────────────────────────────────────────
# Mock данни
# ──────────────────────────────────────────────

MOCK_JSONPLACEHOLDER = [
    {"id": 1, "title": "delectus aut autem",     "completed": False},
    {"id": 2, "title": "quis ut nam facilis",    "completed": False},
    {"id": 3, "title": "fugiat veniam minus",    "completed": False},
]

MOCK_DUMMYJSON = {
    "todos": [
        {"id": 1, "todo": "Do something nice",   "completed": True},
        {"id": 2, "todo": "Remember to hydrate", "completed": True},
        {"id": 3, "todo": "Read a good book",    "completed": False},
    ]
}


# ──────────────────────────────────────────────
# Бекенд клиенти
# ──────────────────────────────────────────────

def fetch_from_jsonplaceholder(simulate_error: bool = False) -> list[dict]:
    if simulate_error:
        REQUEST_COUNTER.labels(backend="jsonplaceholder", status="failure").inc()
        raise requests.exceptions.ConnectionError("JSONPlaceholder не е достъпен")

    REQUEST_COUNTER.labels(backend="jsonplaceholder", status="success").inc()
    return [
        {"id": t["id"], "title": t["title"], "done": t["completed"]}
        for t in MOCK_JSONPLACEHOLDER
    ]


def fetch_from_dummyjson(simulate_error: bool = False) -> list[dict]:
    if simulate_error:
        REQUEST_COUNTER.labels(backend="dummyjson", status="failure").inc()
        raise requests.exceptions.ConnectionError("DummyJSON не е достъпен")

    REQUEST_COUNTER.labels(backend="dummyjson", status="success").inc()
    return [
        {"id": t["id"], "title": t["todo"], "done": t["completed"]}
        for t in MOCK_DUMMYJSON["todos"]
    ]


# ──────────────────────────────────────────────
# Fallback оркестратор
# ──────────────────────────────────────────────

def fetch_todos(
    primary_error: bool = False,
    fallback_error: bool = False,
    limit: int = 3,
) -> list[dict]:

    # ── Стъпка 1: Основен бекенд ──────────────
    try:
        log.info("Заявка към основен бекенд", extra={"backend": "jsonplaceholder"})
        todos = fetch_from_jsonplaceholder(simulate_error=primary_error)
        log.info("Успешен отговор", extra={"backend": "jsonplaceholder", "records": len(todos)})
        return todos[:limit]

    except requests.exceptions.ConnectionError as exc:
        # JSON лог при задействане на fallback
        log.warning(
            "Основен бекенд се провали — задействам fallback",
            extra={
                "event":        "fallback_triggered",
                "from_backend": "jsonplaceholder",
                "to_backend":   "dummyjson",
                "reason":       str(exc),
            },
        )
        # Prometheus: увеличаваме брояча
        FALLBACK_COUNTER.labels(
            from_backend="jsonplaceholder",
            to_backend="dummyjson",
        ).inc()

    # ── Стъпка 2: Резервен бекенд (Fallback) ──
    try:
        log.info("Заявка към резервен бекенд", extra={"backend": "dummyjson"})
        todos = fetch_from_dummyjson(simulate_error=fallback_error)
        log.info("Успешен отговор от резервен бекенд", extra={"backend": "dummyjson", "records": len(todos)})
        return todos[:limit]

    except requests.exceptions.ConnectionError as exc:
        log.error(
            "Резервен бекенд също се провали",
            extra={
                "event":   "all_backends_failed",
                "backend": "dummyjson",
                "reason":  str(exc),
            },
        )

    # ── Стъпка 3: Всички опции изчерпани ──────
    raise RuntimeError("Всички бекенди са недостъпни. Опитайте по-късно.")


# ──────────────────────────────────────────────
# Помощна функция за извеждане
# ──────────────────────────────────────────────

def print_todos(todos: list[dict]) -> None:
    for t in todos:
        mark = "✓" if t["done"] else "✗"
        print(f"    [{mark}] #{t['id']:>3}  {t['title']}")


# ──────────────────────────────────────────────
# Главна програма
# ──────────────────────────────────────────────

if __name__ == "__main__":

    # Стартираме Prometheus /metrics сървъра в background нишка
    start_http_server(8000)
    print("Prometheus /metrics достъпен на http://localhost:8000/metrics\n")

    separator = "=" * 55

    # Сценарий 1 — всичко работи нормално
    print(f"\n{separator}")
    print("СЦЕНАРИЙ 1: Основният бекенд работи нормално")
    print(separator)
    todos = fetch_todos(primary_error=False, fallback_error=False)
    print_todos(todos)

    # Сценарий 2 — основният бекенд пада, fallback влиза
    print(f"\n{separator}")
    print("СЦЕНАРИЙ 2: Основен ПАДА → Fallback влиза в действие")
    print(separator)
    todos = fetch_todos(primary_error=True, fallback_error=False)
    print_todos(todos)

    # Сценарий 3 — задействаме fallback още 2 пъти (брояч = 3)
    print(f"\n{separator}")
    print("СЦЕНАРИЙ 3: Fallback още 2 пъти (общо 3 задействания)")
    print(separator)
    for _ in range(2):
        todos = fetch_todos(primary_error=True, fallback_error=False)
    print_todos(todos)

    # Сценарий 4 — и двата бекенда паднали
    print(f"\n{separator}")
    print("СЦЕНАРИЙ 4: И двата бекенда са ПАДНАЛИ")
    print(separator)
    try:
        fetch_todos(primary_error=True, fallback_error=True)
    except RuntimeError as e:
        print(f"    Грешка: {e}")

    # Показваме текущата стойност на брояча
    fallback_value = FALLBACK_COUNTER.labels(
        from_backend="jsonplaceholder",
        to_backend="dummyjson",
    )._value.get()
    print(f"\n>>> fallback_triggered_total: {fallback_value:.0f} задействания")

    # Оставяме сървъра да работи, за да може потребителят да провери /metrics
    print("\nОтворете http://localhost:8000/metrics за да видите всички метрики.")
    print("Натиснете Ctrl+C за изход.\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Спрян.")
