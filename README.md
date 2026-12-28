# TecnoTech Ecuador — Smart Data Center

Sistema de control de acceso a las salas del data center y monitoreo ambiental, con un **Arduino UNO** como lector físico (tarjeta RFID + teclado) y nodo de temperatura (DHT22 + ventilador PWM).

- **Backend:** Python 3.11+ con Flask 3, arquitectura MVC (rutas → controladores → modelos → vistas).
- **Base de datos:** MariaDB 10.11 o MySQL 8 con **SQLAlchemy 2** (ORM) y el controlador **PyMySQL**. Usuario de aplicación con permisos mínimos por tabla.
- **Autenticación:** contraseñas con **bcrypt**; segundo factor con un **autenticador propio** (TOTP RFC 6238 de 4 dígitos que cambia cada 2 minutos), sin depender de Google.
- **Hardware:** Arduino UNO por USB (puerto serie, 115200 baudios). Firmware en `arduino/`.
- **Wi-Fi:** sincroniza las credenciales con FreeRADIUS (`radius.radcheck`), para que cada persona entre al Wi-Fi con su cédula y su contraseña.
- **Frontend:** HTML, CSS y JavaScript sin frameworks, con plantillas Jinja y CSP estricta.
- **Servidor:** nginx + gunicorn + systemd en Rocky Linux 10, protegido con Fail2Ban (archivos en `despliegue/`).

---

## 1. Ejecutar en Windows (desarrollo)

### 1.1 Base de datos

En **MySQL Workbench** o **HeidiSQL**, con el usuario `root`:

Ejecute **completos** los dos scripts, **en este orden**:

| Orden | Script | Qué crea |
|---|---|---|
| 1 | `database/tecnotech.sql` | Base `tecnotech` (10 tablas y datos iniciales) y el usuario `usuariotec` con permisos mínimos |
| 2 | `database/radius.sql` | Base `radius` (tablas de FreeRADIUS para el Wi-Fi) y los permisos de `usuariotec` sobre ella |

`radius.sql` necesita que `usuariotec` ya exista; por eso va segundo. Los dos sirven igual para MariaDB y MySQL 8.

Usuario de la base: `usuariotec` · contraseña: `uno234cinco`.

> ⚠️ Cada script **borra y vuelve a crear** su base: se pierden los datos. Puede repetir uno solo sin afectar al otro.

### 1.2 Archivo `.env`

Copie `.env.example` como `.env` (en la raíz del proyecto, junto a este README) y complete al menos:

| Variable | Valor |
|---|---|
| `SECRET_KEY` | `py -c "import secrets; print(secrets.token_hex(32))"` |
| `DB_USER` / `DB_PASS` | `usuariotec` / `uno234cinco` |
| `CLAVE_CIFRADO` | `py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` (después de instalar las dependencias) |
| `SERIAL_PUERTO` | `COM3` (el que tenga el Arduino) o vacío si aún no lo conecta |
| `RADIUS_DB` | `radius` (nombre de la base de FreeRADIUS; opcional, ya es el valor por defecto) |

El `.env` **nunca** se sube a Git. Use valores distintos en Windows, en la máquina virtual y en la nube.

### 1.3 Entorno e instalación

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 1.4 Iniciar

```powershell
cd my-app
python run.py
```

Abra http://127.0.0.1:5000

> Si actualiza desde la versión anterior: ejecute de nuevo `database/tecnotech.sql` y `database/radius.sql`, agregue al `.env` las variables nuevas de `.env.example` y vuelva a correr `pip install -r requirements.txt` (cambió `mysql-connector-python` por SQLAlchemy + PyMySQL).

---

## 2. Usuarios iniciales

Los integrantes del grupo, con sus cédulas reales (el sistema valida el dígito verificador). Cada uno entra con su propia contraseña; en los scripts solo está el hash bcrypt.

| Rol | Nombre | Cédula | Tarjeta (ejemplo) | Salas |
|---|---|---|---|---|
| Administrador | Samuel Vallejo | 0107482689 | A1B2C3D4 | Todas |
| Usuario | Christian Criollo | 0107065617 | 4DA6CB01 | Monitoreo, Servidores, Baterías |
| Usuario | Félix Ayavaca | 0107359804 | 6EDB4906 | Baterías |
| Usuario | Edisson Bravo | 0151229044 | 6D263103 | Infraestructura |
| Usuario | Franklin Carreon | 0150321735 | D4CD1B06 | Monitoreo, Infraestructura |

Ningún usuario tiene todas las salas, para poder demostrar el mensaje "No tiene acceso". Las tarjetas de los usuarios son las capturadas con el lector; puede registrar otras con **Usuarios → Editar → Leer con el lector**.

---

## 3. Modos de autenticación

Se eligen en **Configuración** (sin reiniciar).

| Modo | Qué pide | Uso |
|---|---|---|
| `1FA` | Solo la tarjeta | Demostración del caso inseguro |
| `2FA_TOTP` (por defecto) | Tarjeta + código del **autenticador** del usuario | Modo principal del proyecto |
| `2FA_ADMIN` | Tarjeta + clave de 4 dígitos que genera el administrador | Lógica original del sistema |

### Cómo se ingresa a una sala

Un solo lector sirve para **todas las salas y todos los usuarios**, uno a la vez:

1. El usuario inicia sesión y pulsa **Ingresar** en cualquier sala. La pantalla dice *"Acerque su tarjeta al lector"* y el LED se pone **azul**.
2. Acerca su tarjeta o llavero. Recién ahí se revisa que la tarjeta sea **suya** y que tenga **permiso para esa sala**.
   - Sin permiso, o tarjeta ajena: mensaje de error en la pantalla y LED **rojo parpadeando**.
   - En `1FA`: el foco se enciende en la pantalla, el LED se pone **verde** y el servo abre la puerta 3 s.
   - En `2FA`: la pantalla pide el código, que se escribe en el **teclado físico** (`#` envía, `*` borra). La pantalla muestra los dígitos como puntos.
3. Si pasan 30 s sin tarjeta o sin código, el ingreso se cancela. Si otro usuario está ingresando, sale *"El lector está ocupado"*.

Una tarjeta pasada sin que nadie haya pulsado **Ingresar** no abre nada (LED rojo). Con el lector configurado, la tarjeta **no se puede escribir a mano**: solo vale la tarjeta física. Sin Arduino (`SERIAL_PUERTO` vacío) la pantalla permite escribir la tarjeta y el código, para probar el software.

### Autenticador propio (2FA_TOTP)

1. El administrador abre **Usuarios → Autenticador** del usuario y aparece un **código QR**. El QR **no lleva la llave**: lleva una invitación que vale **10 minutos** y sirve **una sola vez**.
2. El usuario lo escanea con la cámara del teléfono y escribe **su cédula y contraseña**. Solo si son del dueño de la invitación, el servidor entrega la llave a ese teléfono.
3. El teléfono muestra el primer código y el usuario lo escribe para **confirmar**. Recién ahí se activa (el autenticador anterior deja de servir).
4. Desde entonces el teléfono muestra un código nuevo cada 2 minutos, sin internet. No hay que volver a escanear; solo si cambia de teléfono o borra los datos del navegador, el administrador genera otro QR.

Si otra persona escanea el QR, no recibe nada sin la contraseña del usuario; 5 intentos fallidos anulan la invitación y cada fallo queda en la auditoría y en el log que lee Fail2Ban. Ni el administrador ve la llave.

Reglas: código de 4 dígitos, cambia cada 120 s, se acepta también el anterior (tolerancia de reloj), **un código no se puede usar dos veces**, y 3 códigos incorrectos bloquean la tarjeta 5 minutos. La llave se guarda cifrada con `CLAVE_CIFRADO` (Fernet) y nunca aparece en logs ni en la auditoría.

Para que el QR funcione desde el teléfono, el teléfono debe llegar al servidor: defina `URL_PUBLICA` (por ejemplo `http://192.168.56.10` o la IP de su PC en la red Wi-Fi) e inicie con `HOST=0.0.0.0`.

### Inicio de sesión del administrador

Si el administrador tiene autenticador registrado, después de la contraseña se le pide el código (`/login/verificacion`). Los usuarios normales entran solo con contraseña.

---

## 4. Funcionalidades

**Administrador**
- **Monitoreo:** temperatura, humedad y velocidad del ventilador en vivo, gráfico de las últimas lecturas, estado del lector (con los dígitos que se escriben, opcional para la demostración) y últimos eventos del lector.
- **Salas:** crear, editar y eliminar (foto obligatoria, PNG o JPG, máximo 2 MB).
- **Usuarios:** crear y editar con cédula validada; la tarjeta es **opcional** y se puede capturar con el lector físico. **Desactivar** quita el acceso al sistema, a las salas y al Wi-Fi pero conserva el usuario (se puede **Reactivar**). Siguiendo la práctica de un sistema real, los usuarios **no se eliminan**, solo se desactivan. El autenticador se puede **activar** (código QR) o **quitar** desde la misma tabla. No se puede eliminar ni desactivar el propio usuario ni el último administrador. La auditoría y las lecturas de sensores no se borran desde el sistema, porque son el historial.
- **Accesos:** salas por usuario con fecha desde / hasta; cada acceso se puede **editar** (cambiar el período) o **quitar**, sin borrarlo y recrearlo.
- **Cuentas de red:** cuentas que solo tienen Wi-Fi (invitados, proveedores), creadas directamente en el servidor RADIUS (grupo `invitados`) sin ser usuarios del sistema; se crean, se les cambia la contraseña y se eliminan desde el panel, y el *insert* va únicamente a la base `radius`.
- **Generar clave:** solo se usa en el modo `2FA_ADMIN`.
- **Auditoría:** últimos 200 eventos con filtro por tipo, origen (web, lector, sistema) y texto; muestra quién hizo cada cambio. Incluye los intentos de Wi-Fi registrados por FreeRADIUS.
- **Configuración:** modo de autenticación, umbral de alerta de temperatura y cada cuánto se guarda una lectura.

**Usuario**
- Ve las salas con su foto y el botón **Ingresar**: pasa su tarjeta por el lector y, según el modo, escribe su código en el teclado.
- **Notificaciones:** historial de sus ingresos; en `2FA_ADMIN`, además su clave vigente y el botón **Pedir nueva clave**.

---

## 5. Arduino

### 5.1 Conexiones (Arduino UNO, 18 pines)

| Pin | Conexión |
|---|---|
| D2 | DHT22 DATA (10 kΩ a 5 V si el módulo no la trae) |
| D3 | Resistencia 4,7 kΩ → compuerta del MOSFET IRLZ44N del ventilador (PWM); 10 kΩ de D3 a GND |
| D4 | Señal del servo SG90 |
| D5, D6, D7, D8 | Filas F1–F4 del teclado matricial |
| A0, A1, A2 | Columnas C1–C3 del teclado (la columna C4 —A, B, C, D— no se conecta) |
| D9 / D10 | RC522 RST / SDA (SS) |
| D11 / D12 / D13 | RC522 MOSI / MISO / SCK |
| A3 / A4 / A5 | LED RGB rojo / verde / azul (220 Ω cada uno) |

- El **RC522 va a 3,3 V**, no a 5 V.
- El ventilador es de **5 V** (máximo 0,2 A) y se alimenta del pin 5V del Arduino: 5V → ventilador → drenador del MOSFET; fuente del MOSFET a GND. Diodo 1N4007 en antiparalelo con el ventilador (raya hacia +5 V).
- Se usa D3 y no D2 porque en el Arduino UNO el pin 2 no tiene PWM.
- El LED se configura como cátodo común; si es ánodo común cambie `LED_ANODO_COMUN = true` en el firmware.

### 5.2 Cargar el firmware

1. Arduino IDE → **Herramientas → Administrar bibliotecas** e instale: **MFRC522**, **Keypad** (Mark Stanley), **DHT sensor library** (Adafruit, acepte instalar *Adafruit Unified Sensor*). `Servo` ya viene incluida.
2. Abra `arduino/tecnotech_nodos/tecnotech_nodos.ino`.
3. Placa **Arduino Uno**, puerto **COMx** (los clones usan el chip CH340; si Windows no lo reconoce instale su controlador).
4. **Subir**. En el Monitor Serie (115200) debe aparecer `READY` y cada 2,5 s una línea `ENV:...`.
5. **Cierre el Monitor Serie** antes de iniciar la aplicación: el puerto solo lo puede abrir un programa.

### 5.3 Conectar con la aplicación

En el `.env`:

```
SERIAL_PUERTO=COM3            # Windows (Administrador de dispositivos > Puertos COM y LPT)
SERIAL_PUERTO=/dev/ttyUSB0    # Linux, clon CH340 (/dev/ttyACM0 en un Arduino original)
```

La aplicación abre el puerto al iniciar, se reconecta sola cada 5 s si se desconecta el cable, y registra `ARDUINO_CONECTADO` / `ARDUINO_DESCONECTADO` en la auditoría.

**En la máquina virtual (VMware):** con la VM encendida, menú **VM → Removable Devices → (USB-SERIAL CH340) → Connect**. En Rocky el usuario del servicio debe estar en el grupo `dialout` (ya incluido en `despliegue/tecnotech.service`).

### 5.4 Protocolo serie (una línea por mensaje)

| Arduino → aplicación | | Aplicación → Arduino | |
|---|---|---|---|
| `READY` | arrancó | `IDLE` | reposo: LED rojo fijo |
| `ENV:T=27.4;H=61.2;PWM=180` | cada 2,5 s | `WAIT` | esperando código: LED azul fijo |
| `UID:A1B2C3D4` | tarjeta leída | `OPEN` | LED verde + servo abierto 3 s |
| `KEY:5` / `KEY:*` / `KEY:#` | tecla | `DENY` | LED rojo intermitente 1 s |
| `ERR:<texto>` | falla de sensor | `LOCK` | LED rojo intermitente rápido 3 s |
| | | `CAPT` | 2 destellos azules (tarjeta capturada) |

**Toda la decisión de seguridad la toma el servidor**; el Arduino nunca abre la puerta por su cuenta.

Ventilador: se enciende a 24 °C (se apaga bajo 23 °C, histéresis de 1 °C), 35 % a 24 °C, sube lineal hasta 100 % a 32 °C, con un pulso de arranque de 300 ms. Si el DHT22 falla 3 veces seguidas envía `ERR` y pone el ventilador al 100 % (modo seguro). La temperatura es el promedio de las últimas 4 lecturas.

### 5.5 Probar sin Arduino (simulador)

```powershell
python herramientas\simulador_arduino.py
```

En el `.env`: `SERIAL_PUERTO=socket://127.0.0.1:7777` y en otra terminal `cd my-app` + `python run.py`. En la consola del simulador:

```
t 4DA6CB01     pasa la tarjeta de Christian
k 1234#        escribe 1234 y envía
temp 33.5      fija la temperatura (prueba la alerta)
```

El simulador muestra qué haría el LED/servo con cada orden recibida.

---

## 6. Base de datos

| Tabla | Contenido |
|---|---|
| `rol` | admin, usuario |
| `area` | Salas del data center |
| `usuarios` | Datos personales, cédula (única), tarjeta (única, opcional), contraseña bcrypt, rol, `activo`, llave del autenticador (cifrada) y último código usado |
| `activacion_autenticador` | Invitaciones del QR: hash del ticket, llave pendiente (se borra al confirmar), intentos, vencimiento |
| `acceso_area` | Usuario / sala / fecha desde / fecha hasta |
| `claves` | Claves del modo 2FA_ADMIN; `usada_en` marca el único uso |
| `tipo_evento` | Catálogo de los 39 eventos de auditoría con su categoría |
| `auditoria` | Evento, usuario afectado, **actor** (quién lo hizo), sala, tarjeta, origen (WEB/RFID/SISTEMA), IP, detalle y fecha |
| `configuracion` | Una sola fila: modo, umbral, intervalo |
| `lecturas_ambientales` | Temperatura, humedad, PWM y si estaba en alerta |

Normalización: los estados (clave vigente/expirada/usada, bloqueo por intentos, alerta de temperatura) **se calculan** con consultas en vez de guardarse dos veces; los tipos de evento están en su propio catálogo con clave foránea; las bajas son lógicas (`activo = 0`) para no perder el historial. Las altas, cambios y bajas de usuarios, salas, accesos y configuración se auditan **automáticamente** mediante eventos del ORM (`models/auditoria_automatica.py`), sin guardar contraseñas ni llaves.

Permisos de `usuariotec`: `auditoria` y `lecturas_ambientales` solo admiten `SELECT, INSERT` (nadie puede borrar el historial desde la aplicación); `rol` y `tipo_evento` solo lectura; no puede crear ni borrar tablas.

### Nube (Google Cloud SQL)

`database/tecnotech_cloud.sql` es de la versión anterior (un solo script con `usertech@'%'`) y ya no se usa: el proyecto trabaja en local.

---

## 7. Servidor Rocky Linux 10 (VM1 · 192.168.56.10)

```bash
sudo dnf install -y python3 python3-pip mariadb-server nginx fail2ban git
sudo systemctl enable --now mariadb
sudo useradd --system --home /opt/tecnotech --shell /sbin/nologin tecnotech
sudo git clone <URL del repositorio> /opt/tecnotech
cd /opt/tecnotech
sudo python3 -m venv venv && sudo venv/bin/pip install -r requirements.txt
sudo mariadb < database/tecnotech.sql
sudo mariadb < database/radius.sql
sudo cp .env.example .env && sudo nano .env          # SECRET_KEY y CLAVE_CIFRADO NUEVOS
sudo mkdir -p /var/log/tecnotech
sudo chown -R tecnotech:tecnotech /opt/tecnotech /var/log/tecnotech
sudo chmod 600 /opt/tecnotech/.env
```

Valores del `.env` en el servidor:

```
ENTORNO=local
DETRAS_DE_PROXY=1
URL_PUBLICA=http://192.168.56.10
SERIAL_PUERTO=/dev/ttyUSB0
LOG_DIR=/var/log/tecnotech
RADIUS_SINCRONIZAR=1
RADIUS_DB=radius
```

Servicios (archivos en `despliegue/`):

```bash
sudo cp despliegue/tecnotech.service /etc/systemd/system/
sudo cp despliegue/nginx-tecnotech.conf /etc/nginx/conf.d/tecnotech.conf
sudo cp despliegue/fail2ban/tecnotech.conf  /etc/fail2ban/filter.d/
sudo cp despliegue/fail2ban/tecnotech.local /etc/fail2ban/jail.d/
sudo setsebool -P httpd_can_network_connect 1        # SELinux: nginx -> gunicorn
sudo systemctl daemon-reload
sudo systemctl enable --now tecnotech nginx fail2ban
sudo firewall-cmd --permanent --add-service=http && sudo firewall-cmd --reload
```

- **gunicorn con `--workers 1 --threads 4`**: un solo proceso, porque el puerto del Arduino solo lo puede abrir uno; los hilos atienden la web en paralelo.
- **ProxyFix** (`DETRAS_DE_PROXY=1`) hace que la aplicación vea la IP real del cliente que le pasa nginx; sin eso Fail2Ban bloquearía 127.0.0.1.
- **Fail2Ban** lee `app.log`. Líneas que cuentan como fallo:
  ```
  ... WARNING tecnotech.seguridad: LOGIN_FAIL ip=192.168.56.1 cedula='0107482689'
  ... WARNING tecnotech.seguridad: LOGIN_2FA_FAIL ip=192.168.56.1 cedula='0107482689'
  ... WARNING tecnotech.seguridad: ACCESO_FAIL ip=192.168.56.1 motivo=INCORRECTA
  ```
  5 fallos en 10 minutos bloquean la IP 30 minutos. Probar el filtro:
  `sudo fail2ban-regex /var/log/tecnotech/app.log /etc/fail2ban/filter.d/tecnotech.conf`
  Ver bloqueos: `sudo fail2ban-client status tecnotech`.
- Ver el servicio: `sudo systemctl status tecnotech` y `sudo journalctl -u tecnotech -f`.
- Comprobación rápida: `curl http://127.0.0.1:8000/salud`.

---

## 8. Seguridad

- Contraseñas con **bcrypt** (costo 12). Los usuarios con hash antiguo (scrypt) se migran solos a bcrypt al iniciar sesión, y queda en la auditoría.
- Política de contraseñas: 8 a 64 caracteres (máx. 72 bytes, límite de bcrypt) con mayúscula, minúscula, número y símbolo.
- Cédula ecuatoriana validada con el dígito verificador (módulo 10).
- Bloqueo de cuenta tras 5 inicios de sesión fallidos (15 min), bloqueo de tarjeta tras 3 códigos fallidos (5 min), códigos de un solo uso.
- SQLAlchemy con parámetros enlazados (sin SQL armado con texto del usuario); el log de SQLAlchemy está apagado y oculta los parámetros.
- Token CSRF en todos los formularios y peticiones; cabeceras CSP, X-Frame-Options y nosniff; permisos por rol en el servidor.
- Los logs nunca contienen contraseñas, códigos ni llaves; la IP se escribe antes que cualquier dato del usuario para que nadie pueda falsificar una línea de Fail2Ban.
- Credenciales solo en `.env` (fuera de Git).

---

## 9. Estructura

```
ProyElec/
├── arduino/tecnotech_nodos/        Firmware del Arduino UNO
├── database/
│   ├── tecnotech.sql               1) Base de la aplicación y usuario usuariotec
│   ├── radius.sql                  2) Base del Wi-Fi (FreeRADIUS)
│   └── tecnotech_cloud.sql         Versión anterior para la nube (ya no se usa)
├── despliegue/                     systemd, nginx y Fail2Ban para Rocky Linux
├── herramientas/
│   └── simulador_arduino.py        Arduino simulado para pruebas
├── my-app/
│   ├── run.py                      Punto de entrada
│   ├── app.py                      Creación de la aplicación Flask
│   ├── config.py                   Parámetros y variables de entorno
│   ├── conexion/conexionBD.py      Motor y sesiones de SQLAlchemy
│   ├── models/                     Entidades ORM y consultas por tabla
│   ├── controllers/                Lógica (acceso, lector, usuarios, configuración...)
│   ├── hardware/arduino.py         Comunicación serie con el Arduino
│   ├── servicios/radius.py         Sincronización con FreeRADIUS
│   ├── routers/                    Rutas (auth, admin, usuario, api, errores)
│   ├── seguridad/                  Contraseñas, TOTP, cifrado, validaciones, logs, CSRF
│   ├── templates/                  Vistas HTML
│   └── static/                     CSS, JavaScript e imágenes
├── .env.example                    Plantilla de variables de entorno
├── Dockerfile                      Imagen para Cloud Run
└── requirements.txt                Dependencias de Python
```

## 10. Parámetros (`my-app/config.py`)

| Parámetro | Valor | Significado |
|---|---|---|
| `LONGITUDES_TARJETA` | `(8, 14)` | Largos aceptados del UID (4 o 7 bytes) |
| `LONGITUD_CLAVE` / `VIGENCIA_CLAVE_MIN` / `INTENTOS_CLAVE` | `4` / `2` / `3` | Clave del administrador (modo 2FA_ADMIN) |
| `TOTP_DIGITOS` / `TOTP_INTERVALO` | `4` / `120` | Código del autenticador |
| `INTENTOS_TOTP` / `BLOQUEO_TOTP_MIN` | `3` / `5` | Bloqueo de la tarjeta por códigos erróneos |
| `VENTANA_CODIGO_SEG` | `30` | Segundos para escribir el código tras pasar la tarjeta en el lector |
| `LECTOR_CREAR_SEG` | `30` | Segundos que el lector espera una tarjeta para registrarla |
| `INTENTOS_LOGIN` / `BLOQUEO_LOGIN_MIN` | `5` / `15` | Bloqueo de cuenta |
| `SESION_MIN` | `30` | Cierre de sesión por inactividad |
| `COSTO_BCRYPT` | `12` | Costo de bcrypt |
| `SEGUNDOS_FOCO` | `60` | Segundos que la luz queda encendida en la pantalla web |
| `RADIUS_SINCRONIZAR` / `RADIUS_DB` | `1` / `radius` | Copiar credenciales al Wi-Fi y nombre de la base de FreeRADIUS |
