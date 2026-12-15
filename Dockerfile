# Imagen para Cloud Run (Linux). Las credenciales NO van aquí: llegan como variables
# de entorno desde Secret Manager al desplegar.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENTORNO=nube

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY my-app ./my-app
RUN useradd --create-home tecnotech && chown -R tecnotech /app/my-app/static/img/areas
USER tecnotech

CMD exec gunicorn --chdir my-app --bind :${PORT:-8080} --workers 2 --threads 4 --timeout 60 run:app
