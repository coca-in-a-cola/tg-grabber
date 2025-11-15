# Telegram Forwarder Bot

## Что делает
Пересылает новые сообщения из одного или нескольких **каналов‑источников** в **целевой канал**.

## Быстрый старт
1) Установите Python 3.10+  
2) В каталоге с ботом выполните:
```bash
python -m venv .venv
. .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
3) Откройте `config.json` и заполните:
- `bot_token` — токен от @BotFather
- `target_chat_id` — ID целевого канала (отрицательное число вида -100…)
- `source_chat_ids` — список ID исходных каналов
- `allowed_types` — опциональный список типов сообщений (например, `["text", "photo"]`), иначе пересылается всё
- `dedup_store` — путь к sqlite базе для защиты от дублей (по умолчанию `forwarder.sqlite3` рядом со скриптом)

4) Дайте боту права:
- В каждом **исходном** канале — добавьте бота **администратором** с правом читать посты.
- В **целевом** канале — администратор с правом публиковать сообщения.

5) Запуск:
```bash
python bot_forwarder.py
```

## Примечания
- Скрипт использует `copy_message` — сохраняет медиа и подпись.
- Для альбомов сообщения копируются по одному (без группировки), что обычно приемлемо.
- Если исходный канал **закрытый** и бот не может читать — потребуется Telethon‑клиент с аккаунтом пользователя (не входит в этот минимальный пример).

## Systemd (по желанию)
Создайте `/etc/systemd/system/tele-forwarder.service`:
```
[Unit]
Description=Telegram Forwarder Bot
After=network-online.target

[Service]
User=youruser
WorkingDirectory=/path/to/tele_forward_bot
Environment="PATH=/path/to/tele_forward_bot/.venv/bin"
ExecStart=/path/to/tele_forward_bot/.venv/bin/python bot_forwarder.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Далее:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tele-forwarder.service
sudo systemctl status tele-forwarder.service -n 100
```

## Как узнать chat_id канала
1) Сделайте канал публичным на минуту и запросите `https://api.telegram.org/bot<token>/getUpdates` после поста.
2) Или перешлите один пост канала боту @userinfobot — он покажет ID в ответе.
