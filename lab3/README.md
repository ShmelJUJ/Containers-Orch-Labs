# ЛР 3. Kubernetes

## Развёртывание Nextcloud и PostgreSQL

В работе использован локальный кластер Kubernetes на Minikube. Кластер запущен на Windows с драйвером Docker. Для управления ресурсами использован `kubectl`.

В качестве тестового приложения развёрнут Nextcloud с базой данных PostgreSQL. Оба приложения запущены с помощью Deployment, по одной реплике на приложение.

### PostgreSQL

Вначале созданы ConfigMap с настройками базы данных, Service `postgres-service` и Deployment `postgres` с образом `postgres:14`. Сервис направляет трафик на Pod с меткой `app: postgres` и портом `5432`.

После создания ресурсов их состояние проверено с помощью `kubectl get` и `kubectl describe`.

![Развёртывание PostgreSQL](screenshots/pg.png)

### Nextcloud

Созданы Secret с паролем администратора и Deployment `nextcloud` с образом `docker.io/nextcloud:stable-apache`. Для подключения к базе данных используется имя сервиса `postgres-service`.

![Развёртывание Nextcloud](screenshots/nextcloud.png)

Nextcloud автоматически выполнил установку с подключением к PostgreSQL. В логах появилось сообщение `Nextcloud was successfully installed`, оба Pod находились в состоянии `Running`.

![Проверка Pod и логов Nextcloud](screenshots/pods.png)

### Подключение извне

Для доступа к веб-интерфейсу Nextcloud создан Service типа NodePort и запущен туннель Minikube:

```powershell
kubectl expose deployment nextcloud --type=NodePort --port=80
minikube service nextcloud
```

![Создание сервиса и туннеля Minikube](screenshots/web.png)

Для просмотра объектов кластера запущен Kubernetes Dashboard:

```powershell
minikube dashboard --url
```

На Dashboard отображаются два работающих Deployment и два Pod.

![Kubernetes Dashboard](screenshots/dashboard.png)

## Выполнение задания

### 1. Перенос учётных данных PostgreSQL в Secret

Из ConfigMap `postgres-configmap` удалены `POSTGRES_USER` и `POSTGRES_PASSWORD`. Для них создан Secret типа `Opaque` с именем `postgres-secret`. В ConfigMap оставлена переменная `POSTGRES_DB`.

Deployment PostgreSQL через `envFrom` получает имя базы из `postgres-configmap`, а имя пользователя и пароль — из `postgres-secret`.

Ресурсы обновлены последовательно. После обновления Deployment PostgreSQL и Nextcloud оба Pod успешно запустились, установка Nextcloud завершилась.

![Обновление ресурсов PostgreSQL](screenshots/1.%20add%20pg%20secret-1.png)

Вывод `kubectl describe` подтверждает, что в ConfigMap остался только `POSTGRES_DB`, а пользователь и пароль находятся в Secret.

![Проверка ConfigMap и Secret PostgreSQL](screenshots/1.%20add%20pg%20secret-2.png)

### 2. Перенос переменных Nextcloud в ConfigMap

Deployment Nextcloud загружает переменные через `envFrom` из двух собственных ресурсов.

| Ресурс | Переменные |
| --- | --- |
| ConfigMap `nextcloud-configmap` | `NEXTCLOUD_UPDATE`, `ALLOW_EMPTY_PASSWORD`, `NEXTCLOUD_TRUSTED_DOMAINS`, `POSTGRES_HOST`, `POSTGRES_DB` |
| Secret `nextcloud-secret` | `NEXTCLOUD_ADMIN_USER`, `NEXTCLOUD_ADMIN_PASSWORD`, `POSTGRES_USER`, `POSTGRES_PASSWORD` |

Имя базы и учётные данные PostgreSQL продублированы в ресурсах Nextcloud. При изменении этих параметров нужно обновить обе конфигурации. Для подключения к базе Nextcloud использует DNS-имя сервиса `postgres-service` из `POSTGRES_HOST`.

На скриншоте показан запуск до разделения источников конфигурации. Nextcloud успешно завершил установку, оба Pod находились в состоянии `Running`.

![Создание ConfigMap и обновление Nextcloud](screenshots/2.%20nextcloud%20conf.png)

### 3. Добавление Liveness и Readiness probes

В Deployment Nextcloud добавлены две проверки состояния контейнера.

| Параметр | Liveness | Readiness |
| --- | --- | --- |
| Тип | TCP | HTTP GET |
| Порт | `http` (80) | `http` (80) |
| Путь | — | `/status.php` |
| Начальная задержка | 180 с | 0 с |
| Интервал | 10 с | 5 с |
| Таймаут | 3 с | 3 с |
| Порог последовательных ошибок | 3 | 3 |

Liveness-проба проверяет доступность порта Apache. Начальная задержка в 180 секунд позволяет Nextcloud завершить первоначальную установку. После трёх последовательных неудачных проверок Kubernetes перезапускает контейнер.

Readiness-проба отправляет HTTP-запрос к `/status.php` с заголовком `Host: 127.0.0.1`. Если проверка не проходит, Pod становится неготовым и исключается из маршрутизации трафика через Service.

После применения манифеста команда `kubectl rollout status deployment/nextcloud` дождалась готовности новой реплики. Оба Pod находятся в состоянии `Running`, а параметры проб видны в выводе `kubectl describe deployment nextcloud`.

![Проверка Liveness и Readiness](screenshots/3.%20prob.png)


## Ответы на дополнительные вопросы

### 1. Важен ли порядок выполнения манифестов? Почему?

Порядок важен для корректного запуска приложения. Kubernetes позволяет создать Deployment до связанных с ним ConfigMap и Secret, однако контейнеры Pod не запустятся до появления обязательных источников конфигурации. После создания недостающих ресурсов Kubernetes повторит попытку запуска.

Service можно создать до или после Deployment, поскольку он автоматически связывается с Pod по меткам. PostgreSQL следует запустить до Nextcloud и дождаться его готовности, так как Nextcloud использует базу данных при первоначальной установке.

### 2. Что произойдёт при масштабировании PostgreSQL с одной реплики до нуля и обратно?

При уменьшении количества реплик до нуля Deployment удалит Pod PostgreSQL. Service `postgres-service` останется в кластере, но у него не будет доступного Pod, поэтому Nextcloud временно потеряет связь с базой данных.

При увеличении количества реплик обратно до единицы Kubernetes создаст новый Pod PostgreSQL. В текущем манифесте отсутствует постоянный том, поэтому база данных и созданные ранее пользователи PostgreSQL будут потеряны. Nextcloud, сохранивший свою конфигурацию подключения к прежней базе, не сможет корректно выполнить вход или получить данные пользователей из пустой базы.

Для восстановления работоспособности учебного стенда потребуется заново инициализировать Nextcloud с новой базой. Чтобы сохранять данные PostgreSQL между пересозданиями Pod, необходимо использовать постоянный том через PersistentVolumeClaim.
