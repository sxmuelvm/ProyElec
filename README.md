# TecnoTech Ecuador — Control de acceso a salas del Data Center

Sistema web de control de acceso por áreas con doble validación: **código de tarjeta + código de 4 dígitos** generado por el administrador.

- **Backend:** Python 3.11+ con Flask 3, arquitectura MVC (rutas → controladores → modelos → vistas).
- **Base de datos:** MySQL 8 (consultas parametrizadas, usuario de aplicación con permisos mínimos).
- **Frontend:** HTML, CSS y JavaScript sin frameworks, con plantillas Jinja.
- **Contenedor:** `Dockerfile` para Google Cloud Run.

## Ejecutar en local (Windows)

1. **Base de datos.** En MySQL Workbench, con el usuario `root`, abra `database/tecnotech.sql` y ejecútelo completo (⚡).
   - Crea la base `tecnotech` con sus 6 tablas, los datos iniciales y el usuario `usertech`.
   - Si la base ya existe, **la borra y la vuelve a crear**: se pierden los datos cargados.
   - La contraseña de `usertech` está en la sección 5 del script.
2. **Archivo `.env`.** Copie `.env.example` como `.env` en la raíz del proyecto y complete:
   - `DB_PASS`: la misma contraseña de `usertech` del paso 1.
   - `SECRET_KEY`: mínimo 32 caracteres aleatorios. Para generarla:
     ```powershell
     python -c "import secrets; print(secrets.token_hex(32))"
     ```
3. **Entorno e instalación:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
4. **Iniciar:**
   ```powershell
   cd my-app
   python run.py
   ```
   Abra http://127.0.0.1:5000

## Usuarios iniciales

| Rol | Nombre | Cédula | Contraseña | Tarjeta | Salas |
|---|---|---|---|---|---|
| Administrador | Samuel Vallejo | 0000000001 | Admin2026* | A1B2C3D4 | Todas |
| Usuario | Christian Criollo | 0000000002 | Usuario2026* | A3F2C19B | Monitoreo, Baterías |
| Usuario | Cristian Marín | 0000000003 | Usuario2026* | 04A1B2C3D4E5F6 | Servidores, Infraestructura |
| Usuario | Félix Ayavaca | 0000000004 | Usuario2026* | 5D7E9F1A | Baterías |
| Usuario | Edisson Bravo | 0000000005 | Usuario2026* | 7C3E9A12B4D6F8 | Infraestructura |

Ningún usuario tiene todas las salas, para poder demostrar el mensaje "No tiene acceso".

## Funcionalidades

**Administrador**
- **Salas:** crear, editar y eliminar. La foto es obligatoria (PNG o JPG, máximo 2 MB) y se guarda como `static/img/areas/<id>.png` o `.jpg`.
- **Usuarios:** crear, editar y eliminar, con cédula, nombre, correo, código de tarjeta, rol y contraseña. Búsqueda por cédula (10 dígitos, exacta) o por nombre (mínimo 3 letras, en cualquier orden).
- **Accesos:** asigna a cada usuario una o varias salas, con fecha desde y fecha hasta. Asignar una sala que el usuario ya tenía actualiza sus fechas.
- **Generar clave:** busca al usuario (con lista desplegable mientras escribe) y genera su código de 4 dígitos. También muestra las solicitudes pendientes y las últimas claves con su estado (Vigente / Expirada).
- **Auditoría:** últimos 200 eventos, con filtro por tipo de evento y por cédula, nombre o tarjeta.
- **Notificaciones:** solicitudes de clave nueva de los usuarios.

**Usuario**
- Ve todas las salas con su foto y el botón **Ingresar**.
- Si no tiene permiso para la sala, aparece **"No tiene acceso"** sin pedirle ningún dato.
- Con permiso, ingresa en un solo campo primero su **código de tarjeta** y luego el **código de 4 dígitos**.
- Acceso correcto: la luz se enciende **1 minuto** y luego se apaga.
- **Notificaciones:** su código vigente y el tiempo restante, y el historial de sus ingresos.
- **Pedir nueva clave:** botón en la barra superior. Solo se habilita si el código expiró, ya se usó, se bloqueó o nunca tuvo uno, y no hay otra solicitud pendiente.

## Validación del ingreso (en este orden)

1. El código de tarjeta tiene 8 o 14 caracteres hexadecimales y pertenece al usuario.
2. El usuario tiene permiso para esa sala y la fecha actual está entre su fecha desde y su fecha hasta.
3. El código tiene 4 dígitos.
4. Se compara solo con el **código más reciente** del usuario.
5. El código no ha expirado (1 minuto) ni se ha usado (un solo uso).
6. Hay menos de 3 intentos fallidos con ese código; al tercero se bloquea y hay que pedir otro.

El código vale para cualquier sala a la que el usuario tenga acceso. Cada intento queda registrado en Auditoría.

## Parámetros

Se cambian en `my-app/config.py`:

| Parámetro | Valor | Significado |
|---|---|---|
| `LONGITUDES_TARJETA` | `(8, 14)` | Longitudes aceptadas del código de tarjeta |
| `LONGITUD_CLAVE` | `4` | Dígitos del código de acceso |
| `VIGENCIA_CLAVE_MIN` | `1` | Minutos de validez del código |
| `INTENTOS_CLAVE` | `3` | Intentos fallidos permitidos por código |
| `SEGUNDOS_FOCO` | `60` | Segundos que la luz queda encendida |
| `INTENTOS_LOGIN` / `BLOQUEO_LOGIN_MIN` | `5` / `15` | Intentos fallidos de inicio de sesión antes de bloquear la cuenta y minutos de bloqueo |
| `SESION_MIN` | `30` | Minutos de inactividad antes de cerrar la sesión |
| `ESPERA_SOLICITUD_MIN` | `10` | Minutos que una solicitud de clave sin atender impide enviar otra |
| `FOTO_MAX_BYTES` | 2 MB | Tamaño máximo de la foto de una sala |

## Base de datos

| Tabla | Contenido |
|---|---|
| `rol` | admin, usuario |
| `area` | Salas del data center |
| `usuarios` | Datos personales, código de tarjeta (único), contraseña (hash scrypt) y rol |
| `acceso_area` | Usuario / sala / fecha desde / fecha hasta (un usuario no puede tener la misma sala dos veces) |
| `claves` | Usuario / código / fecha inicio / fecha fin (inicio + 1 minuto) |
| `auditoria` | Ingresos, intentos, claves generadas y solicitudes |

El estado Vigente / Expirada del código se calcula en la consulta:
```sql
SELECT c.id_clave, u.nombre_usuario, c.clave, c.fecha_inicio, c.fecha_fin,
       IF(NOW() <= c.fecha_fin, 'Vigente', 'Expirada') AS estado
FROM claves c JOIN usuarios u ON u.id_usuario = c.id_usuario
ORDER BY c.id_clave DESC;
```

## Seguridad

- La aplicación se conecta con `usertech`, que solo tiene `SELECT, INSERT, UPDATE, DELETE` sobre `tecnotech` (no puede crear ni borrar tablas).
- Contraseñas guardadas con hash scrypt; política de 8 a 64 caracteres con mayúscula, minúscula, número y símbolo, sin espacios.
- Consultas SQL parametrizadas, token CSRF en todos los formularios y peticiones que modifican datos, y cabeceras de seguridad (CSP, X-Frame-Options, nosniff).
- Permisos verificados en el servidor por rol; un usuario no puede abrir pantallas del administrador.
- Credenciales solo en `.env`, que no se sube a Git (`.gitignore`).

## Estructura

```
ProyectoData_Center/
├── database/
│   ├── tecnotech.sql             Base de datos local (usuario usertech@localhost)
│   └── tecnotech_cloud.sql       Base de datos para Google Cloud SQL (usuario usertech@%)
├── my-app/
│   ├── run.py                    Punto de entrada
│   ├── app.py                    Creación de la aplicación Flask
│   ├── config.py                 Parámetros del sistema
│   ├── conexion/                 Conexión a MySQL
│   ├── models/                   Consultas SQL por tabla
│   ├── controllers/              Lógica del sistema
│   ├── routers/                  Rutas (auth, admin, usuario, api, errores)
│   ├── seguridad/                Validaciones, roles, CSRF y cabeceras
│   ├── templates/                Vistas HTML (admin, usuario, errores)
│   └── static/                   CSS, JavaScript e imágenes
├── .env.example                  Plantilla de variables de entorno
├── Dockerfile                    Imagen para Cloud Run
└── requirements.txt              Dependencias de Python
```

## Despliegue en la nube

### 1. Base de datos en Google Cloud SQL

1. Cree una instancia de **Cloud SQL para MySQL 8** y defina la contraseña de `root`.
2. En **Conexiones → Redes autorizadas**, agregue la IP pública de su computadora para poder usar MySQL Workbench.
3. En `database/tecnotech_cloud.sql`, sección 5, cambie `Cambiar_Clave_Nube_2026*` por una contraseña segura y distinta de la local. No suba a Git el archivo con la contraseña real.
4. En MySQL Workbench, conéctese a la **IP pública** de la instancia con `root` y ejecute `tecnotech_cloud.sql` completo (⚡).
   - Crea la base `tecnotech` con los mismos datos iniciales que la versión local.
   - Crea `usertech@'%'` con permisos `SELECT, INSERT, UPDATE, DELETE` sobre `tecnotech`. El host `%` permite que la aplicación se conecte desde fuera del servidor.
5. Para probar el sistema contra la base de la nube desde su computadora, cambie en `.env`:
   - `DB_HOST`: IP pública de la instancia.
   - `DB_PASS`: contraseña de `usertech` del paso 3.

### 2. Docker, Docker Hub, Artifact Registry y Cloud Run

Pendiente.
