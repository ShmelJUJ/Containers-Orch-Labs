# ЛР 4. More Kubernetes

## Развёртывание стенда нагрузочного тестирования vLLM

В Kubernetes перенесён стенд [perf-bench](https://github.com/perf-bench-org/perf-bench) из [ЛР 2](../lab2/README.md). Для работы использован однонодовый кластер Minikube на Windows с драйвером Docker и средой выполнения контейнеров containerd.

В пространстве имён `lab4` развёрнуты три Deployment по одной реплике. Нагрузочный тест запускается отдельным Job. Сервер vLLM работает на том же компьютере в Docker Desktop с доступом к NVIDIA GeForce RTX 5060 Ti. Из кластера он доступен по адресу `host.minikube.internal:18000`.

| Компонент | Назначение |
| --- | --- |
| `victoria-metrics` | Хранит временные ряды и обрабатывает запросы нагрузчика к метрикам. |
| `vmagent` | Каждые 5 секунд опрашивает `/metrics` у vLLM и передаёт данные в VictoriaMetrics. |
| `loadtest` | Отправляет запросы к `/v1/chat/completions`, сопоставляет результаты JMeter с метриками сервера и формирует отчёт. |
| `benchmark-reports` | Читает отчёты с общего тома и позволяет просматривать и скачивать их в браузере. |

### Пространство имён и постоянный том

Для ресурсов стенда создан [Namespace](namespace.yml) с именем `lab4`. Помимо метки `app.kubernetes.io/name`, по которой сервисы выбирают Pod, добавлены метки `app.kubernetes.io/part-of: perf-bench` и `environment: lab`. Для основных и init-контейнеров заданы запросы и лимиты CPU и памяти.

При первом применении манифеста PVC поле `spec` оказалось внутри `metadata`. После исправления отступов Minikube с помощью StorageClass `standard` выделил том объёмом 1 ГиБ. Статус `victoria-metrics-pvc` изменился на `Bound`.

![Проверка меток Namespace и привязки PVC к постоянному тому](screenshots/ns%20%2B%20vm.png)

### VictoriaMetrics

В [Deployment](victoria-metrics/deployment.yml) использован образ `victoriametrics/victoria-metrics:v1.102.0`. Том подключён к `/storage`, этот же каталог указан в аргументе `-storageDataPath`. При обновлении по стратегии `Recreate` старый Pod завершается до запуска нового, поэтому два экземпляра VictoriaMetrics не пишут в один каталог одновременно.

Обе HTTP-пробы обращаются к `/health` на порту `8428`. Readiness проверяет готовность Pod принимать запросы через Service, liveness позволяет перезапустить контейнер при повторяющихся сбоях.

![Создание Deployment VictoriaMetrics и проверка параметров Pod](screenshots/vm-deployment.png)

Для доступа внутри кластера создан [Service](victoria-metrics/service.yml) типа ClusterIP. В EndpointSlice появился адрес Pod с портом `8428`. Для подключения с компьютера использован `kubectl port-forward`.

```powershell
kubectl port-forward -n lab4 service/victoria-metrics 8428:8428
```

![Service VictoriaMetrics, EndpointSlice и проброс порта](screenshots/vm-service.png)

Интерфейс VMUI открылся по адресу [http://localhost:8428/vmui/](http://localhost:8428/vmui/).

![Веб-интерфейс VictoriaMetrics](screenshots/vm-ui.png)

### vmagent

В [ConfigMap](vmagent/configmap.yml) под ключом `config.yml` сохранена конфигурация сбора метрик. После исправления опечатки в поле `kind` содержимое проверено командой `kubectl describe configmap vmagent-config -n lab4`.

![Создание vmagent-config и проверка адреса vLLM](screenshots/vmagent-configmap.png)

В [Deployment vmagent](vmagent/deployment.yml) файл подключён к обоим контейнерам только для чтения. Init-контейнер `validate-config` запускает vmagent с флагом `-promscrape.config.dryRun`. После проверки файла он завершился с кодом `0`, и Kubernetes запустил основной контейнер.

Основной контейнер отправляет метрики на `http://victoria-metrics:8428/api/v1/write`. Для очереди неотправленных данных выделен том `emptyDir` в `/vmagentdata`. При удалении Pod содержимое очереди теряется, уже записанные в VictoriaMetrics данные остаются на PVC.

![Переход Pod из Init в Running и логи обоих контейнеров vmagent](screenshots/vmagent-deployment.png)

На этом этапе vLLM ещё не был запущен. В логах появлялось `connection refused`, а запрос `up{job="vllm"}` в VictoriaMetrics возвращал `0`. После запуска модели значение изменилось на `1`. Перезапускать vmagent не потребовалось.

### Сервис просмотра отчётов

Для просмотра результатов после завершения Job разработан веб-сервис `benchmark-reports` на Python с FastAPI и Uvicorn. Исходники и Dockerfile находятся в каталоге `benchmark-reports` отдельного проекта `perf-bench`. Образ сервиса собран локально и загружен в Minikube. Команды сборки выполнялись из каталога `lab4` в PowerShell.

```powershell
$perfBench = 'E:\projects\perf-bench'
docker build -t benchmark-reports:lab4 "$perfBench\benchmark-reports"
minikube image load benchmark-reports:lab4
```

Для отчётов создан отдельный [PVC](benchmark-reports/pvc.yml) `loadtest-results` объёмом 1 ГиБ. Режим `ReadWriteOnce` позволяет подключить том к нескольким Pod на одной ноде. Job записывает результаты в `/results`, а веб-сервис монтирует этот же том с `readOnly: true`.

![Оба PVC в состоянии Bound и список образов Minikube](screenshots/bench-reports-pvc.png)

В [Deployment](benchmark-reports/deployment.yml) использован собственный образ `benchmark-reports:lab4`. Liveness-проба обращается к `/health`. Readiness-проба на `/ready` дополнительно проверяет, доступен ли каталог отчётов для чтения. Пустой каталог считается допустимым состоянием.

![Запуск benchmark-reports и логи Uvicorn](screenshots/bench-reports-deployment.png)

[Service](benchmark-reports/service.yml) принимает соединения на порту `80` и направляет их на именованный порт `http` контейнера (`8080`).

![Проверка Service и EndpointSlice для benchmark-reports](screenshots/bench-reports-service.png)

При первом пробросе на локальный порт `8080` браузер отображал интерфейс другого приложения. Для просмотра отчётов использован порт `8888`.

```powershell
kubectl port-forward -n lab4 service/benchmark-reports 8888:80
```

До запуска Job на странице [http://localhost:8888](http://localhost:8888) список отчётов был пуст.

![Веб-интерфейс до нагрузочного тестирования](screenshots/bench-reports-ui.png)

## Нагрузочное тестирование

### Конфигурация Job

Для нагрузчика созданы три ConfigMap.

| ConfigMap | Содержимое | Использование |
| --- | --- | --- |
| [loadtest-config](loadtest/configmap.yml) | `test.properties`, `VLLM_HOST`, `VLLM_PORT` | Настройки профиля и адрес сервера для обоих контейнеров |
| [loadtest-dataset](loadtest/dataset-configmap.yml) | `prompts.csv` | 10 запросов в колонке `prompt` |
| [loadtest-init](loadtest/init-configmap.yml) | `init.py` из ЛР 2 | Проверка свежести метрик перед запуском JMeter |

На скриншоте показан первоначальный вариант профиля с разгоном и удержанием по 300 секунд. Перед запуском адрес vLLM вынесен из `test.properties` в ключи `VLLM_HOST` и `VLLM_PORT`. В [Job](loadtest/job.yml) оба контейнера получают их через `configMapKeyRef`. Нагрузчик формирует из них `LT_VLLM_BASEURL` и `LT_TARGET_URL`. В каталог `/config` через `items` подключён только файл `test.properties`.

![Первоначальная конфигурация нагрузчика и датасет](screenshots/loadtest-configmaps.png)

При интенсивности 10 запросов в минуту нагрузчик рассчитывает 63 потока с тактом 378 секунд и округляет разгон вверх до целого такта. Чтобы сохранить общую длительность профиля 10 минут, в итоговой конфигурации заданы 378 секунд разгона и 222 секунды удержания.

### Запуск модели и нагрузчика

Образ нагрузчика собран по [Dockerfile из ЛР 1](../lab1/Dockerfile) с исходниками из локального проекта `perf-bench`. Для init-контейнера использован образ `python:3.12.10-slim`.

```powershell
docker build -t perf-bench/loadtest:lab4 -f ../lab1/Dockerfile $perfBench
minikube image load perf-bench/loadtest:lab4
minikube image load python:3.12.10-slim
```

Для запуска модели использован [Docker Compose](vllm/compose.yaml). В образ vLLM 0.35.0 добавлен GGUF-плагин с адаптером Qwen3.5. В сборке скорректированы импорты конфигурации и выбор текстовой архитектуры. На GPU загружена [Qwen3.5-4B в формате GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) с квантизацией `Q4_K_M`. Веса сохраняются в именованном томе `hf-cache`.

После пробного запроса к модели в VictoriaMetrics проверено наличие счётчиков токенов, метрик очереди, занятости KV-кеша и гистограмм задержек. Затем запущен Job.

```powershell
kubectl create -f loadtest/job.yml
kubectl logs -n lab4 job/loadtest -c wait-for-metrics
kubectl logs -n lab4 job/loadtest -c loadtest
kubectl get jobs -n lab4
```

Init-контейнер `wait-for-metrics` дождался новой точки `vllm:prompt_tokens_total` с метками `job="vllm"` и `instance="host.minikube.internal:18000"`. Нагрузчик проверил доступность модели и метрик, выполнил тест и записал отчёт на общий том. Job завершился со статусом `Complete`, Pod — `Completed` без перезапусков.

### Результаты

За весь прогон `20261222-235540` JMeter зарегистрировал **101 запрос, все завершились с HTTP 200**. Между отправкой первого и последнего запросов прошло 599,7 секунды. С учётом подготовки JMeter и ожидания последних ответов прогон занял 647 секунд.

В итоговом отчёте `perf-bench` показатели рассчитаны только за 222 секунды удержания нагрузки. В это окно попало 37 запросов.

| Показатель за время удержания | Значение |
| --- | ---: |
| Целевая и фактическая интенсивность | 10 запросов/мин |
| Успешные запросы | 37 из 37 |
| Среднее время ответа | 42,65 с |
| 95-й перцентиль времени ответа | 42,96 с |
| Средняя суммарная скорость генерации | 169 токенов/с |
| Максимальная наблюдаемая занятость KV-кеша | 10,4 % |
| Максимальная наблюдаемая длина очереди | 0 |

При заданной интенсивности и пороге SLA 360 секунд нагрузчик выставил 100 баллов из 100. Тест подтвердил, что стенд выдерживает 10 запросов в минуту при генерации 1024 токенов на запрос. Предельная пропускная способность модели в этой работе не определялась.

На графиках VMUI для `job="vllm"` видны начало и окончание нагрузки. Во время теста использование CPU держалось в основном на уровне 0,014–0,016 ядра, а после завершения запросов снизилось до 0,002 ядра. Объём оперативной памяти процесса (RSS) за показанный интервал вырос примерно на 1,6 МБ. Использование видеопамяти на этих графиках не отображается.

![Использование CPU и оперативной памяти процесса vLLM во время нагрузочного теста](screenshots/VM%20after%20Job.png)

После завершения Job в веб-интерфейсе появился отчёт `20261222-235540`. Скачанный через `benchmark-reports` файл `report.txt` побайтово совпал с файлом на PVC. После остановки vLLM отчёт остался доступен.

![Отчёт завершённого прогона в benchmark-reports](screenshots/UI%20after%20job.png)
