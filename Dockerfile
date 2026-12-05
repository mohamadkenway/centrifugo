FROM python:3.13-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY server.py /app/server.py
COPY public /app/public

USER 10001:10001
EXPOSE 3000
CMD ["python", "/app/server.py"]

