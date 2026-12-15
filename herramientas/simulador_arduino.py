"""Simulador del Arduino para probar sin hardware.

Uso: ejecute este archivo y ponga en el .env SERIAL_PUERTO=socket://127.0.0.1:7777
Órdenes: t <UID> (tarjeta) · k <teclas> (teclado) · temp <°C> · q (salir)"""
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
            # Misma regla del firmware: 24 °C enciende, bajo 23 °C apaga, 32 °C al máximo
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
