-- =====================================================================
--  TecnoTech Ecuador - Base de datos para GOOGLE CLOUD SQL (MySQL 8)
--  Ejecutar UNA sola vez desde MySQL Workbench conectado a la IP pública
--  de la instancia de Cloud SQL con el usuario root.
--  ANTES de ejecutar: cambie la contraseña de usertech (sección 5) por una
--  segura y distinta de la local. Esa misma va en DB_PASS de Cloud Run.
--  (Para la base local siga usando database/tecnotech.sql)
-- =====================================================================

SET NAMES utf8mb4;

-- ========== 1. LIMPIEZA ==========
DROP DATABASE IF EXISTS tecnotech;
DROP USER IF EXISTS 'usertech'@'%';

-- ========== 2. BASE DE DATOS ==========
CREATE DATABASE tecnotech CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE tecnotech;

CREATE TABLE rol (
  id_rol      INT AUTO_INCREMENT PRIMARY KEY,
  nombre_rol  VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE area (
  id_area          INT AUTO_INCREMENT PRIMARY KEY,
  nombre_area      VARCHAR(50)  NOT NULL UNIQUE,
  descripcion_area VARCHAR(150),
  ubicacion_area   VARCHAR(100)
);

CREATE TABLE usuarios (
  id_usuario       INT AUTO_INCREMENT PRIMARY KEY,
  cedula           CHAR(10)     NOT NULL UNIQUE,
  nombre_usuario   VARCHAR(50)  NOT NULL,
  apellido_usuario VARCHAR(50)  NOT NULL,
  correo           VARCHAR(100) NOT NULL UNIQUE,
  codigo_tarjeta   VARCHAR(20)  NOT NULL UNIQUE,
  password         VARCHAR(255) NOT NULL,
  id_rol           INT NOT NULL,
  FOREIGN KEY (id_rol) REFERENCES rol(id_rol)
);

CREATE TABLE acceso_area (
  id_acceso_area INT AUTO_INCREMENT PRIMARY KEY,
  id_usuario     INT  NOT NULL,
  id_area        INT  NOT NULL,
  fecha_desde    DATE NOT NULL,
  fecha_hasta    DATE NOT NULL,
  UNIQUE (id_usuario, id_area),
  FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE CASCADE,
  FOREIGN KEY (id_area)    REFERENCES area(id_area)
);

CREATE TABLE claves (
  id_clave     INT AUTO_INCREMENT PRIMARY KEY,
  id_usuario   INT      NOT NULL,
  clave        CHAR(4)  NOT NULL,
  fecha_inicio DATETIME NOT NULL,
  fecha_fin    DATETIME NOT NULL,
  INDEX idx_claves_usuario (id_usuario, fecha_inicio),
  FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE CASCADE
);

CREATE TABLE auditoria (
  id_auditoria   INT AUTO_INCREMENT PRIMARY KEY,
  id_usuario     INT NULL,
  id_area        INT NULL,
  codigo_tarjeta VARCHAR(20) NULL,
  evento         VARCHAR(30) NOT NULL,
  origen         ENUM('WEB','RFID') NOT NULL,
  fecha          DATETIME NOT NULL,
  INDEX idx_auditoria_usuario (id_usuario, evento, fecha),
  FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario) ON DELETE SET NULL,
  FOREIGN KEY (id_area)    REFERENCES area(id_area)        ON DELETE SET NULL
);

-- ========== 3. DATOS INICIALES ==========
INSERT INTO rol (id_rol, nombre_rol) VALUES (1, 'admin'), (2, 'usuario');

-- El id de cada sala coincide con su foto: static/img/areas/<id>.png
INSERT INTO area (id_area, nombre_area, descripcion_area, ubicacion_area) VALUES
(1, 'Sala de Monitoreo',       'Supervisión de servicios 24/7', 'Piso 1'),
(2, 'Sala de Servidores',      'Racks y servidores',            'Piso 2'),
(3, 'Sala de Baterías',        'Bancos de baterías y UPS',      'Piso 2'),
(4, 'Sala de Infraestructura', 'Energía y climatización',       'Piso 3');

-- ========== 4. USUARIOS (integrantes del grupo) ==========
-- Contraseñas: Samuel = Admin2026*   |   los demás = Usuario2026*
-- (se guardan como hash scrypt, nunca en texto plano)
INSERT INTO usuarios (cedula, nombre_usuario, apellido_usuario, correo, codigo_tarjeta, password, id_rol) VALUES
('0000000001', 'Samuel', 'Vallejo', 'samuel.vallejo@tecnotech.test', 'A1B2C3D4',
 'scrypt:32768:8:1$Bkb6hNuDi12wuQMA$d152501b70fa9dc99b311900286910a2cbc4342d479c8c1965417ad0fffcaaad07ed50c8cbf63c2cb26950d8529b862eed0c0d2d42acefe7435d9a397c01b3d9', 1),
('0000000002', 'Christian', 'Criollo', 'christian.criollo@tecnotech.test', 'A3F2C19B',
 'scrypt:32768:8:1$Nz8Q6vcBwbs61WOU$447cbdeee8873e3046fb1f02a82c2e385c61892c9b29b18c181e0f5984f349275422db681a5771842db9d8752d47018636d6d1747f6475fef6b8e143be1cca3a', 2),
('0000000003', 'Cristian', 'Marín', 'cristian.marin@tecnotech.test', '04A1B2C3D4E5F6',
 'scrypt:32768:8:1$0rscuK7K6ibwyBIe$2b2bf0055eab7f3daa97e32e56f869c6a08d3058aaa4c89ea987ebe9391db06927cf98c8f56bc0ca1c34061a1a08952da645db092afb667574eacbdc86f20e7a', 2),
('0000000004', 'Félix', 'Ayavaca', 'felix.ayavaca@tecnotech.test', '5D7E9F1A',
 'scrypt:32768:8:1$Coprdk9JRoiyLqiZ$0c14a1529d2d5abb8f1879ed516ae55826b24fb8d2be0a990543b781c7a1f9238a8785b43c5c1777b0f5f74b6f8cdbbc7cbadc3ccdc7e2b0ccd8093f48783444', 2),
('0000000005', 'Edisson', 'Bravo', 'edisson.bravo@tecnotech.test', '7C3E9A12B4D6F8',
 'scrypt:32768:8:1$zk07I7TrcNvieaqt$4945c59b89638a36c58b06e2241f65e5b6217310805a4a16274aaf0a67d9987c74b3796af2a427a9e768e02d0880953f5e5812ae58927c6dde7a26a539208d1f', 2);

-- Cada usuario puede tener una o varias áreas (el administrador tiene todas y no necesita filas).
-- Nadie tiene todas: así se puede demostrar el mensaje "No tiene acceso".
INSERT INTO acceso_area (id_usuario, id_area, fecha_desde, fecha_hasta) VALUES
(2, 1, CURDATE(), CURDATE() + INTERVAL 30 DAY),   -- Christian Criollo -> Sala de Monitoreo
(2, 3, CURDATE(), CURDATE() + INTERVAL 30 DAY),   -- Christian Criollo -> Sala de Baterías
(3, 2, CURDATE(), CURDATE() + INTERVAL 30 DAY),   -- Cristian Marín    -> Sala de Servidores
(3, 4, CURDATE(), CURDATE() + INTERVAL 30 DAY),   -- Cristian Marín    -> Sala de Infraestructura
(4, 3, CURDATE(), CURDATE() + INTERVAL 30 DAY),   -- Félix Ayavaca     -> Sala de Baterías
(5, 4, CURDATE(), CURDATE() + INTERVAL 30 DAY);   -- Edisson Bravo     -> Sala de Infraestructura

-- ========== 5. USUARIO DE LA APLICACIÓN (mínimo privilegio) ==========
-- En la nube el host es '%' porque la aplicación (Cloud Run) se conecta desde fuera del servidor.
CREATE USER 'usertech'@'%' IDENTIFIED BY 'uno234cinco';
GRANT SELECT, INSERT, UPDATE, DELETE ON tecnotech.* TO 'usertech'@'%';
SHOW GRANTS FOR 'usertech'@'%';

-- ========== 6. CONSULTA DE CLAVES (estado calculado, sin columna) ==========
-- SELECT c.id_clave, u.nombre_usuario, c.clave, c.fecha_inicio, c.fecha_fin,
--        IF(NOW() <= c.fecha_fin, 'Vigente', 'Expirada') AS estado
-- FROM claves c JOIN usuarios u ON u.id_usuario = c.id_usuario
-- ORDER BY c.id_clave DESC;
