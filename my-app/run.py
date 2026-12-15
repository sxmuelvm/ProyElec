"""Punto de entrada: cd my-app y python run.py

Con el Arduino conectado use un solo proceso (gunicorn --workers 1),
porque el puerto serie solo lo puede abrir uno."""
import os

from app import crear_app

app = crear_app()

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")),
            debug=False, threaded=True)
