"""
Стартира /metrics сървъра + генерира fallback трафик в реално време.
Prometheus scrape-ва данните на порт 8000.
"""
import importlib.util, time, random, threading

spec = importlib.util.spec_from_file_location(
    "fallback_mod",
    "/home/yasen/Projects/SoftwareInjenerstvoKRLast/fallback_mock_demo.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

mod.start_http_server(8000)
print("Metrics на http://localhost:8000/metrics — генерирам трафик...")

request_num = 0
while True:
    request_num += 1
    # Всяка 2-ра заявка задейства fallback
    primary_err  = (request_num % 2 == 0)
    fallback_err = False
    try:
        mod.fetch_todos(primary_error=primary_err, fallback_error=fallback_err)
    except RuntimeError:
        pass
    time.sleep(3)
