"""Punto de entrada. Local: python run.py | Nube: gunicorn --chdir my-app run:app"""
import os

from app import crear_app

app = crear_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
