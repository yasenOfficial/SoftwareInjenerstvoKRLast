import requests
import logging

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

# ========================
# Конфигурация на бекендите
# ========================

BACKENDS = [
    {
        "name": "JSONPlaceholder",
        "url": "https://jsonplaceholder.typicode.com/todos",
        "normalizer": lambda data: [
            {"id": t["id"], "title": t["title"], "done": t["completed"]}
            for t in data
        ],
    },
    {
        "name": "DummyJSON",
        "url": "https://dummyjson.com/todos",
        "normalizer": lambda data: [
            {"id": t["id"], "title": t["todo"], "done": t["completed"]}
            for t in data["todos"]
        ],
    },
]


# ========================
# Fallback логика
# ========================

def fetch_todos_with_fallback(limit: int = 5) -> list[dict]:
    """
    Опитва да извлече todos от всеки бекенд по ред.
    Ако основният се провали, преминава към следващия (fallback).
    Връща резултат от първия успешен бекенд.
    """
    last_error = None

    for backend in BACKENDS:
        name = backend["name"]
        url  = backend["url"]

        try:
            log.info(f"Опитвам се да се свържа с {name} ({url}) ...")
            response = requests.get(url, timeout=5)
            response.raise_for_status()          # хвърля грешка при 4xx / 5xx

            raw  = response.json()
            todos = backend["normalizer"](raw)[:limit]

            log.info(f"Успешно получени {len(todos)} записа от {name}.")
            return todos

        except requests.exceptions.ConnectionError as e:
            last_error = e
            log.warning(f"{name}: няма връзка — {e}")

        except requests.exceptions.Timeout:
            last_error = TimeoutError(f"{name} не отговори навреме")
            log.warning(f"{name}: timeout")

        except requests.exceptions.HTTPError as e:
            last_error = e
            log.warning(f"{name}: HTTP грешка — {e}")

        except Exception as e:
            last_error = e
            log.warning(f"{name}: неочаквана грешка — {e}")

        log.info("Превключвам към резервен бекенд (fallback)...")

    # Всички бекенди се провалиха
    raise RuntimeError(
        f"Всички бекенди са недостъпни. Последна грешка: {last_error}"
    )


# ========================
# Демонстрация
# ========================

if __name__ == "__main__":
    print("\n--- НОРМАЛЕН СЛУЧАЙ (и двата бекенда работят) ---")
    todos = fetch_todos_with_fallback(limit=3)
    for t in todos:
        status = "✓" if t["done"] else "✗"
        print(f"  [{status}] #{t['id']:>3}  {t['title']}")

    print("\n--- СИМУЛИРАНА ГРЕШКА НА ОСНОВНИЯ БЕКЕНД ---")

    # Временно заменяме URL-а на основния бекенд с невалиден адрес
    original_url = BACKENDS[0]["url"]
    BACKENDS[0]["url"] = "https://THIS-DOES-NOT-EXIST.example.com/todos"

    try:
        todos = fetch_todos_with_fallback(limit=3)
        print("Получени данни (от резервния бекенд):")
        for t in todos:
            status = "✓" if t["done"] else "✗"
            print(f"  [{status}] #{t['id']:>3}  {t['title']}")
    finally:
        BACKENDS[0]["url"] = original_url  # възстановяваме

    print("\n--- СИМУЛИРАНА ГРЕШКА И НА ДВАТА БЕКЕНДА ---")
    saved = [BACKENDS[0]["url"], BACKENDS[1]["url"]]
    BACKENDS[0]["url"] = "https://invalid-primary.example.com/todos"
    BACKENDS[1]["url"] = "https://invalid-secondary.example.com/todos"

    try:
        fetch_todos_with_fallback(limit=3)
    except RuntimeError as e:
        print(f"  Очаквана грешка: {e}")
    finally:
        BACKENDS[0]["url"] = saved[0]
        BACKENDS[1]["url"] = saved[1]
