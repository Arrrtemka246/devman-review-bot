# Деплой на Ubuntu с systemd

Шаблон рассчитан на Linux с Python 3.10, systemd и установленным Git. Версию Python нужно проверить на конкретном сервере: зависимость python-telegram-bot 13.15 используется в существующем проекте. Сначала выполните SSH-шаги урока и туториал systemd на отдельном учебном боте.

## Подготовка

На сервере создайте отдельного пользователя и каталог приложения:

```sh
sudo useradd --system --user-group --home-dir /opt/devman-review-bot --shell /usr/sbin/nologin devmanbot
sudo install -d -o "$USER" -g "$USER" -m 755 /opt/devman-review-bot
git clone git@github.com:Arrrtemka246/devman-review-bot.git /opt/devman-review-bot
cd /opt/devman-review-bot
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
```

Команды создания пользователя и клонирования нужны один раз. Репозиторий должен содержать изменения деплоя. Для SSH используйте уже настроенный ключ; не копируйте приватный ключ с компьютера на сервер.

Создайте файл конфигурации и заполните его на сервере:

```sh
sudo install -o root -g root -m 600 .env.example /etc/devman-review-bot.env
sudoedit /etc/devman-review-bot.env
```

Задайте три обязательные переменные и пару `LOGGER_BOT_TOKEN`/`LOGGER_CHAT_ID` для отдельного бота мониторинга. Предварительно начните с ним диалог или добавьте в учебный канал. Не оставляйте локальный `PROXY_URL=http://127.0.0.1:...` на сервере, если такого прокси там нет. Не публикуйте файл конфигурации.

Для ручного запуска из SSH-сессии можно создать локальный `.env` с теми же переменными, выполнить `.venv/bin/python bot.py`, проверить уведомления, а затем остановить процесс перед запуском systemd. Удалите дублирующий файл с сервера после переноса конфигурации в `/etc`.

## Установка службы

```sh
sudo chown -R root:root /opt/devman-review-bot
sudo chmod -R go-w /opt/devman-review-bot
sudo install -o root -g root -m 644 deploy/devman-review-bot.service /etc/systemd/system/devman-review-bot.service
sudo systemctl daemon-reload
sudo systemctl enable --now devman-review-bot
sudo systemctl status devman-review-bot --no-pager
sudo journalctl -u devman-review-bot -n 50 --no-pager
```

Код и venv должны быть доступны на чтение и исполнение пользователю `devmanbot`; файл в `/etc` читает systemd от root. После перезагрузки сервера и повторного SSH-входа проверьте `systemctl is-active devman-review-bot`. Ожидается `active`. Не перезагружайте сервер с другими работающими проектами без согласования.

## Проверка логирования

В тестовой конфигурации передайте исключение через `logger.exception()` внутри `except`; отдельный бот должен прислать traceback. Автотест с делением на ноль проверяет обработчик без реальных сообщений:

```sh
.venv/bin/python -m unittest -v test_telegram_logging
```

Реальную доставку и работоспособность после перезагрузки можно подтвердить только на сервере. Обработчик скрывает настроенные API-токены в отправляемом сообщении, не допускает рекурсии и не останавливает основной процесс при сбое доставки логов. Логи systemd доступны локально; не добавляйте секреты в сообщения приложения.

## Сдача

Урок требует SSH-доступ проверяющего с root/sudo. Перед добавлением ключа нужно отдельное согласие владельца сервера. После согласования добавьте официальный публичный ключ из шага 12, проверьте права и укажите преподавателю адрес, пользователя и нестандартный порт. Подготовка файлов сама по себе не означает сдачу урока: нужны запуск, проверки, отправка и принятие ревью.
