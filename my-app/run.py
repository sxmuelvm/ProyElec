"""Punto de entrada.

  Local (Windows o Linux):  cd my-app  y  python run.py
  Servidor Linux:           gunicorn --chdir my-app --workers 1 --threads 4 --bind 127.0.0.1:8000 run:app
  Nube (Cloud Run):         ver Dockerfile

IMPORTANTE: con el Arduino conectado use UN solo proceso (python run.py, o gunicorn con
--workers 1). Cada proceso intentaría abrir el mismo puerto serie y solo uno puede tenerlo.
Por eso aquí debug=False: el modo debug de Flask arranca un segundo proceso (recargador).
"""
import os

from app import crear_app

app = crear_app()

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")),
            debug=False, threaded=True)
