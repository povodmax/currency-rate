FROM python:3.11-slim

ENV POETRY_VERSION=1.8.2

# Установка Poetry
RUN pip install "poetry==$POETRY_VERSION"

# Рабочая директория
WORKDIR /app

# Копируем проект (включая pyproject.toml и весь код)
COPY . .

# Установка зависимостей в изолированный virtualenv проекта
RUN rm -rf .venv \
    && poetry config virtualenvs.in-project true \
    && poetry install --no-interaction --no-ansi --only main

# Открываем порт для webhook-сервера
EXPOSE 8080

# Команда запуска
CMD ["/app/.venv/bin/python", "cyrates/bot/bot.py"]
