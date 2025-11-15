FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot_forwarder.py config.json ./
# forwarder.sqlite3 будет создан внутри контейнера (в volume)
CMD ["python", "bot_forwarder.py"]
