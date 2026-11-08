# FileGator и code-server

FileGator управляет файлами через браузер, а code-server предоставляет VS Code Web. Оба сервиса используют одну директорию `workspace/`.

| Доступ | URL по умолчанию |
|--------|------------------|
| FileGator напрямую | `http://127.0.0.1:8088/` |
| code-server напрямую | `http://127.0.0.1:8443/` |
| Через Caddy | `https://<FILEGATOR_HOST>/` и `https://<CODE_SERVER_HOST>/` |

## Запуск

Предварительно нужна внешняя Docker-сеть `infra` (`docker network create infra`, если её ещё нет).

```bash
cd file-browsers
cp .env.example .env
```

Оставьте `FILE_BROWSERS_UID=33` и `FILE_BROWSERS_GID=33`: это UID/GID `www-data` в FileGator, поэтому оба контейнера смогут редактировать файлы друг друга. Замените `CODE_SERVER_PASSWORD` на длинный уникальный пароль. Подготовьте каталоги и права:

```bash
mkdir -p workspace code-server-config
sudo chown -R 33:33 workspace
sudo chmod 2775 workspace
sudo chown -R 33:33 code-server-config
```

Файлы будут принадлежать UID/GID 33 на хосте. Для редактирования их обычным пользователем хоста добавьте его в группу 33 и перелогиньтесь либо используйте `sudo`; при смене UID/GID code-server проверьте права для файлов, уже созданных FileGator.

Запустите сервисы:

```bash
docker compose up -d
docker compose ps
```

FileGator при первом запуске использует `admin` / `admin123`. Сразу войдите и смените пароль в разделе Users. Пользователи и состояние хранятся в Docker volume `file-browsers_filegator_private`. code-server использует `CODE_SERVER_PASSWORD` из `.env`.

## Общие файлы

Файлы на хосте находятся в `file-browsers/workspace/`. Созданные или изменённые там файлы сразу видны в обоих приложениях. Не складывайте сюда секреты: каждый, кто может войти в любой из сервисов, получает доступ к общему содержимому.

## Caddy

Оставьте `FILE_BROWSERS_BIND_ADDRESS=127.0.0.1` для локальных портов. В `reverse-proxy/.env` задайте `FILEGATOR_HOST` и `CODE_SERVER_HOST`, скопируйте обновлённый `Caddyfile.example` в `Caddyfile` (если ещё не копировали) и примените конфигурацию:

```bash
cd ../reverse-proxy
docker compose up -d
```

Внешний доступ должен идти через HTTPS и использовать надёжные пароли. code-server даёт доступ к терминалу и файлам, поэтому не публикуйте его без защиты.

## Данные и обслуживание

- `workspace/` — пользовательские файлы; резервируйте обязательно.
- Docker volume `file-browsers_filegator_private` — учётные записи FileGator, сессии и состояние; включите его в резервную копию.
- `code-server-config/` — конфигурация и расширения code-server; можно восстановить повторной настройкой, но для сохранения окружения также включите в резервную копию.
- `.env` — пароль code-server; храните отдельно и не добавляйте в Git.

Имя тома FileGator указано для стандартного имени Compose-проекта `file-browsers`. Если задан `COMPOSE_PROJECT_NAME`, проверьте фактическое имя командой `docker volume ls`.

```bash
docker compose logs -f
docker compose pull
docker compose up -d
docker compose down
```

`docker compose down` сохраняет каталоги и файлы. Не удаляйте их при обновлении стека.

## Тесты

Из корня репозитория установите тестовые зависимости и браузер Playwright, затем запустите проверки:

```bash
python3 -m pip install -e '.[test]'
python3 -m playwright install chromium
pytest -q tests/test_file_browsers.py
```

Интеграционные тесты запускают отдельный Compose-проект с временной рабочей папкой и удаляют только созданный ими Docker volume. Они проверяют конфигурацию и общий mount, доступность обоих сервисов, вход через браузер и открытие общего файла в code-server.
