import json
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen

target = os.environ["VLLM_HOST"] + ":" + os.environ["VLLM_PORT"]
selector = 'job="vllm",instance=' + json.dumps(target)
metric = "vllm:prompt_tokens_total{" + selector + "}"
query = f"timestamp({metric}) >= {int(time.time())}"
url = "http://victoria-metrics:8428/api/v1/query?" + urlencode({"query": query})
deadline = time.monotonic() + 120
print(f"Ожидаем свежие метрики vLLM от {target}")
while time.monotonic() < deadline:
    try:
        with urlopen(url, timeout=3) as response:
            result = json.load(response)["data"]["result"]
        if result:
            print("VictoriaMetrics получил метрики vLLM")
            break
    except (OSError, ValueError, KeyError) as error:
        print(f"Ошибка запроса к VictoriaMetrics: {error}")
    time.sleep(2)
else:
    raise SystemExit(f"За 120 с в VictoriaMetrics не появились метрики от {target}")
