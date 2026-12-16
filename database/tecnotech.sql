-- =====================================================================
--  TecnoTech · Smart Data Center
--  Script 1 de 2: base de datos de la aplicación (tecnotech)
--
--  Sirve para MariaDB y MySQL 8. Ejecútelo completo con root:
--      Windows : HeidiSQL o MySQL Workbench
--      Linux   : sudo mariadb < database/tecnotech.sql
--  Después ejecute database/radius.sql.
--
--  ATENCIÓN: borra y vuelve a crear la base tecnotech.
-- =====================================================================

SET NAMES utf8mb4;

-- ========== 1. LIMPIEZA ==========
DROP DATABASE IF EXISTS tecnotech_dc;          -- base de prueba anterior
DROP DATABASE IF EXISTS tecnotech;
DROP USER IF EXISTS 'usertech'@'localhost';    -- usuario anterior de la aplicación

-- ========== 2. BASE DE DATOS ==========
CREATE DATABASE tecnotech CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE tecnotech;

-- Catálogo de roles del sistema
CREATE TABLE rol (
  id_rol      INT AUTO_INCREMENT PRIMARY KEY,
  nombre_rol  VARCHAR(20) NOT NULL UNIQUE
);

-- Salas del data center
CREATE TABLE area (
  id_area          INT AUTO_INCREMENT PRIMARY KEY,
  nombre_area      VARCHAR(50)  NOT NULL UNIQUE,
  descripcion_area VARCHAR(150),
  ubicacion_area   VARCHAR(100)
);

-- Personal. Los usuarios se DESACTIVAN (activo = 0), no se borran, para que la
-- auditoría conserve a quién pertenece cada evento.
--   codigo_tarjeta   : UID del llavero o tarjeta RFID (8 o 14 hexadecimales). NULL = sin tarjeta.
--   password         : hash bcrypt (nunca texto plano).
--   totp_secreto     : semilla del autenticador propio (cifrada si CLAVE_CIFRADO está en el .env).
--   totp_ultimo_paso : último intervalo TOTP aceptado; impide reutilizar un código.
CREATE TABLE usuarios (
  id_usuario       INT AUTO_INCREMENT PRIMARY KEY,
  cedula           CHAR(10)     NOT NULL UNIQUE,
  nombre_usuario   VARCHAR(50)  NOT NULL,
  apellido_usuario VARCHAR(50)  NOT NULL,
  correo           VARCHAR(100) NOT NULL UNIQUE,
  codigo_tarjeta   VARCHAR(14)  NULL UNIQUE,
  password         VARCHAR(255) NOT NULL,
  id_rol           INT          NOT NULL,
  activo           TINYINT(1)   NOT NULL DEFAULT 1,
  totp_secreto     VARCHAR(255) NULL,
  totp_ultimo_paso BIGINT       NULL,
  fecha_creacion   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_usuarios_cedula  CHECK (CHAR_LENGTH(cedula) = 10),
  CONSTRAINT ck_usuarios_tarjeta CHECK (codigo_tarjeta IS NULL OR CHAR_LENGTH(codigo_tarjeta) IN (8, 14)),
  CONSTRAINT ck_usuarios_activo  CHECK (activo IN (0, 1)),
  CONSTRAINT fk_usuarios_rol FOREIGN KEY (id_rol) REFERENCES rol(id_rol)
);

-- Invitaciones para activar el autenticador. El QR lleva solo el ticket, nunca la llave.
--   ticket_hash : SHA-256 del ticket (el ticket real solo existe en el QR)
--   secreto     : llave pendiente, cifrada; se borra al confirmar
--   intentos    : fallos de contraseña o de código; al llegar a 5 la invitación se anula
CREATE TABLE activacion_autenticador (
  id_activacion INT AUTO_INCREMENT PRIMARY KEY,
  id_usuario    INT          NOT NULL,
  ticket_hash   CHAR(64)     NOT NULL UNIQUE,
  secreto       VARCHAR(255) NULL,
  intentos      TINYINT      NOT NULL DEFAULT 0,
  creada_en     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expira        DATETIME     NOT NULL,
  entregada_en  DATETIME     NULL,
  confirmada_en DATETIME     NULL,
  INDEX idx_activacion_usuario (id_usuario),
  CONSTRAINT fk_activacion_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE CASCADE
);

-- Permiso de un usuario sobre una sala durante un periodo
CREATE TABLE acceso_area (
  id_acceso_area INT AUTO_INCREMENT PRIMARY KEY,
  id_usuario     INT  NOT NULL,
  id_area        INT  NOT NULL,
  fecha_desde    DATE NOT NULL,
  fecha_hasta    DATE NOT NULL,
  CONSTRAINT uq_acceso_usuario_area UNIQUE (id_usuario, id_area),
  CONSTRAINT ck_acceso_fechas CHECK (fecha_hasta >= fecha_desde),
  CONSTRAINT fk_acceso_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE CASCADE,
  CONSTRAINT fk_acceso_area    FOREIGN KEY (id_area)    REFERENCES area(id_area)
);

-- Códigos de 4 dígitos generados por el administrador (modo 2FA-Administrador).
-- Un solo uso: usada_en se llena cuando el código abre la puerta.
CREATE TABLE claves (
  id_clave     INT AUTO_INCREMENT PRIMARY KEY,
  id_usuario   INT      NOT NULL,
  clave        CHAR(4)  NOT NULL,
  fecha_inicio DATETIME NOT NULL,
  fecha_fin    DATETIME NOT NULL,
  usada_en     DATETIME NULL,
  INDEX idx_claves_usuario (id_usuario, fecha_inicio),
  CONSTRAINT ck_claves_fechas CHECK (fecha_fin > fecha_inicio),
  CONSTRAINT fk_claves_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE CASCADE
);

-- Catálogo de eventos de auditoría (evita repetir textos y garantiza códigos válidos)
CREATE TABLE tipo_evento (
  codigo      VARCHAR(30) PRIMARY KEY,
  descripcion VARCHAR(80) NOT NULL,
  categoria   ENUM('SESION','ACCESO','CLAVE','ADMIN','SISTEMA') NOT NULL
);

-- Registro de eventos. Solo se inserta y se consulta (usertech no puede modificarlo).
--   id_usuario : usuario al que se refiere el evento
--   id_actor   : usuario que realizó la acción (administrador en cambios de datos)
CREATE TABLE auditoria (
  id_auditoria   BIGINT AUTO_INCREMENT PRIMARY KEY,
  evento         VARCHAR(30)  NOT NULL,
  id_usuario     INT          NULL,
  id_actor       INT          NULL,
  id_area        INT          NULL,
  codigo_tarjeta VARCHAR(20)  NULL,
  origen         ENUM('WEB','RFID','SISTEMA') NOT NULL,
  ip             VARCHAR(45)  NULL,
  detalle        VARCHAR(255) NULL,
  fecha          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_auditoria_usuario (id_usuario, evento, fecha),
  INDEX idx_auditoria_fecha (fecha),
  CONSTRAINT fk_auditoria_evento  FOREIGN KEY (evento)     REFERENCES tipo_evento(codigo),
  CONSTRAINT fk_auditoria_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE SET NULL,
  CONSTRAINT fk_auditoria_actor   FOREIGN KEY (id_actor)   REFERENCES usuarios(id_usuario) ON DELETE SET NULL,
  CONSTRAINT fk_auditoria_area    FOREIGN KEY (id_area)    REFERENCES area(id_area)        ON DELETE SET NULL
);

-- Configuración del sistema: una sola fila (id = 1)
--   modo_auth      : 1FA (solo tarjeta) | 2FA_TOTP (tarjeta + autenticador) | 2FA_ADMIN (tarjeta + clave del administrador)
--   umbral_alerta  : temperatura (°C) a partir de la cual se registra una alerta
--   intervalo_guardado_seg : cada cuántos segundos se guarda una lectura ambiental
CREATE TABLE configuracion (
  id_configuracion       TINYINT      PRIMARY KEY,
  modo_auth              ENUM('1FA','2FA_TOTP','2FA_ADMIN') NOT NULL DEFAULT '2FA_TOTP',
  umbral_alerta          DECIMAL(4,1) NOT NULL DEFAULT 32.0,
  intervalo_guardado_seg INT          NOT NULL DEFAULT 60,
  CONSTRAINT ck_configuracion_unica    CHECK (id_configuracion = 1),
  CONSTRAINT ck_configuracion_umbral   CHECK (umbral_alerta BETWEEN 15 AND 60),
  CONSTRAINT ck_configuracion_interval CHECK (intervalo_guardado_seg BETWEEN 10 AND 3600)
);

-- Lecturas del nodo ambiental (una cada intervalo + una inmediata al cambiar de estado de alerta)
CREATE TABLE lecturas_ambientales (
  id_lectura  BIGINT AUTO_INCREMENT PRIMARY KEY,
  temperatura DECIMAL(4,1) NOT NULL,
  humedad     DECIMAL(4,1) NOT NULL,
  pwm         TINYINT UNSIGNED NOT NULL,
  es_alerta   TINYINT(1)   NOT NULL DEFAULT 0,
  fecha       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_lecturas_fecha (fecha),
  CONSTRAINT ck_lecturas_humedad CHECK (humedad BETWEEN 0 AND 100)
);

-- ========== 3. DATOS INICIALES ==========
INSERT INTO rol (id_rol, nombre_rol) VALUES (1, 'admin'), (2, 'usuario');

-- El id de cada sala coincide con su foto: static/img/areas/<id>.png
INSERT INTO area (id_area, nombre_area, descripcion_area, ubicacion_area) VALUES
(1, 'Sala de Monitoreo',       'Supervisión de servicios 24/7', 'Piso 1'),
(2, 'Sala de Servidores',      'Racks y servidores',            'Piso 2'),
(3, 'Sala de Baterías',        'Bancos de baterías y UPS',      'Piso 2'),
(4, 'Sala de Infraestructura', 'Energía y climatización',       'Piso 3');

INSERT INTO tipo_evento (codigo, descripcion, categoria) VALUES
('LOGIN_OK',                'Ingreso al sistema',                    'SESION'),
('LOGIN_FALLIDO',           'Contraseña incorrecta',                 'SESION'),
('LOGIN_2FA_FALLIDO',       'Código del autenticador incorrecto',    'SESION'),
('LOGOUT',                  'Cierre de sesión',                      'SESION'),
('ACCESO_CONCEDIDO',        'Acceso concedido',                      'ACCESO'),
('SIN_ACCESO',              'Sin acceso a la sala',                  'ACCESO'),
('TARJETA_INVALIDA',        'Tarjeta inválida o no registrada',      'ACCESO'),
('TOTP_INCORRECTO',         'Código del autenticador incorrecto',    'ACCESO'),
('TOTP_REUSADO',            'Código del autenticador ya usado',      'ACCESO'),
('TOTP_BLOQUEADO',          'Tarjeta bloqueada por intentos',        'ACCESO'),
('TOTP_SIN_REGISTRO',       'Usuario sin autenticador registrado',   'ACCESO'),
('TIEMPO_AGOTADO',          'Tiempo para ingresar el código agotado','ACCESO'),
('CLAVE_GENERADA',          'Clave generada',                        'CLAVE'),
('SOLICITUD_CLAVE',         'Solicitud de clave',                    'CLAVE'),
('CLAVE_INCORRECTA',        'Clave incorrecta',                      'CLAVE'),
('CLAVE_EXPIRADA',          'Clave expirada',                        'CLAVE'),
('CLAVE_BLOQUEADA',         'Clave bloqueada',                       'CLAVE'),
('USUARIO_CREADO',          'Usuario creado',                        'ADMIN'),
('USUARIO_MODIFICADO',      'Usuario modificado',                    'ADMIN'),
('USUARIO_DESACTIVADO',     'Usuario desactivado',                   'ADMIN'),
('USUARIO_REACTIVADO',      'Usuario reactivado',                    'ADMIN'),
('USUARIO_ELIMINADO',       'Usuario eliminado',                     'ADMIN'),
('PASSWORD_CAMBIADA',       'Contraseña cambiada',                   'ADMIN'),
('AUTENTICADOR_INVITACION', 'Código QR del autenticador generado',   'ADMIN'),
('AUTENTICADOR_ACTIVADO',   'Autenticador activado por el usuario',  'SESION'),
('AUTENTICADOR_DESACTIVADO','Autenticador desactivado',              'ADMIN'),
('AUTENTICADOR_FALLIDO',    'Intento fallido de activar autenticador','SESION'),
('TARJETA_CAPTURADA',       'Tarjeta leída para registro',           'ADMIN'),
('SALA_CREADA',             'Sala creada',                           'ADMIN'),
('SALA_MODIFICADA',         'Sala modificada',                       'ADMIN'),
('SALA_ELIMINADA',          'Sala eliminada',                        'ADMIN'),
('ACCESO_ASIGNADO',         'Acceso a sala asignado',                'ADMIN'),
('ACCESO_MODIFICADO',       'Fechas de acceso modificadas',          'ADMIN'),
('ACCESO_ELIMINADO',        'Acceso a sala eliminado',               'ADMIN'),
('CONFIG_CAMBIADA',         'Configuración cambiada',                'ADMIN'),
('ALERTA_TEMPERATURA',      'Alerta de temperatura',                 'SISTEMA'),
('TEMPERATURA_NORMAL',      'Temperatura normalizada',               'SISTEMA'),
('ARDUINO_CONECTADO',       'Arduino conectado',                     'SISTEMA'),
('ARDUINO_DESCONECTADO',    'Arduino desconectado',                  'SISTEMA');

-- Un solo lector sirve para todas las salas: el usuario elige la sala en la web
INSERT INTO configuracion (id_configuracion, modo_auth, umbral_alerta, intervalo_guardado_seg)
VALUES (1, '2FA_TOTP', 32.0, 60);

-- ========== 4. USUARIOS (integrantes del grupo) ==========
-- Cada integrante tiene su propia contraseña: aquí solo se guarda el hash bcrypt.
-- Las tarjetas son de ejemplo; cada uno registra la suya con "Leer con el lector".
INSERT INTO usuarios (id_usuario, cedula, nombre_usuario, apellido_usuario, correo, codigo_tarjeta, password, id_rol) VALUES
(1, '0107482689', 'Samuel',    'Vallejo', 'samuel.vallejo@ucuenca.edu.ec',     'A1B2C3D4',       '$2b$12$lPZQc0KOANFgjNpkbCjo8uFvEDZbOXsQjawrnHZjn810L6ksUkr5O', 1),
(2, '0107065617', 'Christian', 'Criollo', 'christian.criollo06@ucuenca.edu.ec', 'A3F2C19B',       '$2b$12$Zde1AJBSjnU6as5xY/hLf.Aaj4zpxO.oYOs4WghvzPtZT1SxiOyBS', 2),
(3, '0107359804', 'Félix',     'Ayavaca', 'felix.ayavaca@ucuenca.edu.ec',      '5D7E9F1A',       '$2b$12$kwh5n/ZXEmT8QLBswC5MsemlAqbfVynj15M6RQX.joyna3yX7iAuS', 2),
(4, '0151229044', 'Edisson',   'Bravo',   'edisson.bravo@ucuenca.edu.ec',      '7C3E9A12B4D6F8', '$2b$12$WBeBJqT6X8PzHrprQEqWCO80MBlSEUbsAkT9NYX5P1OEAvitURhP.', 2),
(5, '0150321735', 'Franklin',  'Carreon', 'franklin.carrion@ucuenca.edu.ec',   '9B4E2F71',       '$2b$12$/3a2zXCCpKhCNzUZ95udEe0e9XrAH3KNUrOuakLqJDmwB8Xa0.V3S', 2);

-- Cada usuario puede tener una o varias salas (el administrador tiene todas y no necesita filas).
-- Nadie tiene todas: así se puede demostrar el mensaje "No tiene acceso".
INSERT INTO acceso_area (id_usuario, id_area, fecha_desde, fecha_hasta) VALUES
(2, 1, CURDATE(), CURDATE() + INTERVAL 60 DAY),   -- Christian Criollo -> Sala de Monitoreo
(2, 2, CURDATE(), CURDATE() + INTERVAL 60 DAY),   -- Christian Criollo -> Sala de Servidores
(2, 3, CURDATE(), CURDATE() + INTERVAL 60 DAY),   -- Christian Criollo -> Sala de Baterías
(3, 3, CURDATE(), CURDATE() + INTERVAL 60 DAY),   -- Félix Ayavaca     -> Sala de Baterías
(4, 4, CURDATE(), CURDATE() + INTERVAL 60 DAY),   -- Edisson Bravo     -> Sala de Infraestructura
(5, 1, CURDATE(), CURDATE() + INTERVAL 60 DAY),   -- Franklin Carreon  -> Sala de Monitoreo
(5, 4, CURDATE(), CURDATE() + INTERVAL 60 DAY);   -- Franklin Carreon  -> Sala de Infraestructura

-- ========== 5. USUARIO DE LA APLICACIÓN (mínimo privilegio) ==========
-- La misma contraseña va en DB_PASS del archivo .env.
-- La auditoría y las lecturas solo admiten SELECT e INSERT: nadie puede borrar el historial.
CREATE USER IF NOT EXISTS 'usuariotec'@'localhost' IDENTIFIED BY 'uno234cinco';
ALTER USER 'usuariotec'@'localhost' IDENTIFIED BY 'uno234cinco';
GRANT SELECT                         ON tecnotech.rol                  TO 'usuariotec'@'localhost';
GRANT SELECT                         ON tecnotech.tipo_evento          TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON tecnotech.area                 TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON tecnotech.usuarios             TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON tecnotech.acceso_area          TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON tecnotech.claves               TO 'usuariotec'@'localhost';
GRANT SELECT, UPDATE                 ON tecnotech.configuracion        TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON tecnotech.activacion_autenticador TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT                 ON tecnotech.auditoria            TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT                 ON tecnotech.lecturas_ambientales TO 'usuariotec'@'localhost';
SHOW GRANTS FOR 'usuariotec'@'localhost';

-- ========== 6. CONSULTAS ÚTILES ==========
-- Estado de las claves del administrador (calculado, sin columna de estado):
-- SELECT c.id_clave, u.nombre_usuario, c.clave, c.fecha_inicio, c.fecha_fin,
--        CASE WHEN c.usada_en IS NOT NULL THEN 'Usada'
--             WHEN NOW() <= c.fecha_fin THEN 'Vigente' ELSE 'Expirada' END AS estado
-- FROM tecnotech.claves c JOIN tecnotech.usuarios u ON u.id_usuario = c.id_usuario
-- ORDER BY c.id_clave DESC;
