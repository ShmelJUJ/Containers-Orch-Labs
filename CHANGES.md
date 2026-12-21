# Изменения

## ЛР 1

- Добавлен образ `Dockerfile.bad` с одностадийной сборкой, запуском от `root` и `ENTRYPOINT` в форме оболочки.
- Для хорошего варианта использована многостадийная сборка с Java 21 JRE, запуском от непривилегированного пользователя и `ENTRYPOINT` в JSON-форме.
- В оба Dockerfile добавлен `VOLUME ["/results"]` для результатов нагрузочных тестов.
- В `README.md` описаны плохие практики, их исправления и случаи, когда контейнеры не подходят.

## ЛР 2

- Добавлен Docker Compose с сервисами `victoria-metrics`, `vmagent`, `init` и `loadtest` в общей сети `loadtest-net`.
- Настроена сборка `loadtest` из Dockerfile первой лабораторной работы.
- Добавлены проверка готовности VictoriaMetrics (`healthcheck`) и зависимости между сервисами (`depends_on`).
- Добавлен `init.py`, который ожидает поступления свежих метрик vLLM в VictoriaMetrics перед запуском нагрузочного теста.
- Настроены именованные тома для метрик, буфера `vmagent` и результатов тестирования. Конфигурация и датасет монтируются только для чтения.
- Добавлен `.env.example` для настройки пути к `perf-bench` и адреса vLLM. Файлы `.env` исключены из Git через `.gitignore`.
- В `lab2/README.md` описаны сервисы, их зависимости, сеть, тома, порядок запуска и ответы на вопросы лабораторной работы.

## ЛР 3

- Добавлены манифесты Deployment для PostgreSQL и Nextcloud в Minikube. Для обоих контейнеров заданы запросы и лимиты CPU и памяти.
- Для подключения Nextcloud к PostgreSQL добавлен Service `postgres-service` на порту `5432`.
- Учётные данные PostgreSQL перенесены из ConfigMap в `postgres-secret`. В `postgres-configmap` оставлено имя базы данных.
- Настройки Nextcloud вынесены в `nextcloud-configmap`, учётные данные администратора — в `nextcloud-secret`.
- Для Nextcloud добавлены TCP-проверка liveness на порту `80` и HTTP-проверка readiness по пути `/status.php`.
- В `lab3/README.md` описаны развёртывание и доступ к Nextcloud через NodePort и туннель Minikube, приведены скриншоты и ответы на дополнительные вопросы.

### Исправление по замечанию преподавателя

- В `nextcloud-configmap` продублировано имя базы `POSTGRES_DB`, в `nextcloud-secret` — `POSTGRES_USER` и `POSTGRES_PASSWORD`.
- Из `envFrom` в Deployment Nextcloud удалены ссылки на `postgres-configmap` и `postgres-secret`. Каждый Deployment использует только собственные ConfigMap и Secret.
