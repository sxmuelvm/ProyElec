"""Simulador del Arduino para probar el sistema sin hardware.

Se comporta como el firmware real: envía READY, una lectura ENV cada 2,5 s y permite
"pasar tarjetas" y "pulsar teclas" escribiendo en la consola. Muestra los comandos que la
aplicación le envía (IDLE, WAIT, OPEN, DENY, LOCK, CAPT).

Uso:
  1. python herramientas/simulador_arduino.py            (escucha en 127.0.0.1:7777)
  2. En el .env:  SERIAL_PUERTO=socket://127.0.0.1:7777
  3. cd my-app  y  python run.py

Órdenes en la consola del simulador:
  t A1B2C3D4     pasar la tarjeta con ese UID
  k 1234#        pulsar teclas (dígitos, * para borrar, # para enviar)
  temp 33.5      fijar la temperatura simulada (°C)
  q              salir
"""
import argparse
import math
import random
import socket
import threading
import time

COLORES = {"IDLE": "LED rojo fijo (reposo)", "WAIT": "LED azul fijo (esperando código)",
           "OPEN": "LED verde + SERVO ABIERTO 3 s", "DENY": "LED rojo intermitente 1 s",
           "LOCK": "LED rojo intermitente rápido 3 s (bloqueo)", "CAPT": "LED azul parpadea 2 veces (tarjeta capturada)"}


class Simulador:
    def __init__(self):
        self.conexion = None
        self.candado = threading.Lock()
        self.temperatura_fija = None
        self.ventilador = False

    def enviar(self, linea):
        with self.candado:
            if self.conexion:
                try:
                    self.conexion.sendall((linea + "\n").encode("ascii"))
                except OSError:
                    self.conexion = None

    def ambiente(self):
        inicio = time.time()
        while True:
            time.sleep(2.5)
            if self.temperatura_fija is not None:
                t = self.temperatura_fija
            else:
                t = 27 + 4 * math.sin((time.time() - inicio) / 60) + random.uniform(-0.2, 0.2)
            h = 55 + random.uniform(-2, 2)
            # misma ley de control que el firmware: se enciende a 24 °C, se apaga bajo 23 °C,
            # 35 % (PWM 90) a 24 °C, lineal hasta 100 % a 32 °C
            if self.ventilador and t < 23:
                self.ventilador = False
            elif not self.ventilador and t >= 24:
                self.ventilador = True
            if not self.ventilador:
                pwm = 0
            elif t >= 32:
                pwm = 255
            elif t <= 24:
                pwm = 90
            else:
                pwm = int(90 + (t - 24) * (255 - 90) / 8)
            self.enviar(f"ENV:T={t:.1f};H={h:.1f};PWM={pwm}")

    def recibir(self, conexion):
        bufer = b""
        while True:
            try:
                datos = conexion.recv(256)
            except OSError:
                break
            if not datos:
                break
            bufer += datos
            while b"\n" in bufer:
                linea, bufer = bufer.split(b"\n", 1)
                comando = linea.decode().strip()
                print(f"\n  <- {comando:5s} {COLORES.get(comando, '')}\n> ", end="", flush=True)
        print("\n  (la aplicación se desconectó)\n> ", end="", flush=True)

    def servir(self, host, puerto):
        servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        servidor.bind((host, puerto))
        servidor.listen(1)
        print(f"Simulador escuchando en {host}:{puerto}. SERIAL_PUERTO=socket://{host}:{puerto}")
        while True:
            conexion, _ = servidor.accept()
            with self.candado:
                self.conexion = conexion
            print("\n  (aplicación conectada)\n> ", end="", flush=True)
            time.sleep(1)
            self.enviar("READY")
            threading.Thread(target=self.recibir, args=(conexion,), daemon=True).start()


def main():
    argumentos = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argumentos.add_argument("--host", default="127.0.0.1")
    argumentos.add_argument("--puerto", type=int, default=7777)
    opciones = argumentos.parse_args()

    sim = Simulador()
    threading.Thread(target=sim.servir, args=(opciones.host, opciones.puerto), daemon=True).start()
    threading.Thread(target=sim.ambiente, daemon=True).start()
    while True:
        try:
            orden = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not orden:
            continue
        if orden == "q":
            break
        partes = orden.split(maxsplit=1)
        if partes[0] == "t" and len(partes) == 2:
            sim.enviar("UID:" + partes[1].upper())
        elif partes[0] == "k" and len(partes) == 2:
            for tecla in partes[1]:
                if tecla in "0123456789*#":
                    sim.enviar("KEY:" + tecla)
                    time.sleep(0.15)
        elif partes[0] == "temp" and len(partes) == 2:
            sim.temperatura_fija = float(partes[1].replace(",", "."))
        else:
            print("Órdenes: t <UID> | k <teclas> | temp <°C> | q")


if __name__ == "__main__":
    main()
