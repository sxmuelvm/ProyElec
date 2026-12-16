-- =====================================================================
--  TecnoTech · Smart Data Center
--  Script 2 de 2: base de datos del Wi-Fi (radius, para FreeRADIUS)
--
--  Ejecútelo DESPUÉS de database/tecnotech.sql (ahí se crea usuariotec).
--  Usuario Wi-Fi = cédula; contraseña = la misma de la aplicación.
--  La aplicación mantiene esta base al día sola; no se edita a mano.
--
--  ATENCIÓN: borra y vuelve a crear la base radius.
-- =====================================================================

SET NAMES utf8mb4;

-- ========== 1. LIMPIEZA ==========
DROP DATABASE IF EXISTS radius;

-- ========== 2. TABLAS DE FREERADIUS ==========
-- Nombres y columnas del esquema oficial de FreeRADIUS: no se cambian.
CREATE DATABASE radius CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE radius;

CREATE TABLE IF NOT EXISTS radcheck (
  id        INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
  username  VARCHAR(64)  NOT NULL DEFAULT '',
  attribute VARCHAR(64)  NOT NULL DEFAULT '',
  op        CHAR(2)      NOT NULL DEFAULT '==',
  value     VARCHAR(253) NOT NULL DEFAULT '',
  PRIMARY KEY (id),
  KEY username (username(32))
);

CREATE TABLE IF NOT EXISTS radreply (
  id        INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
  username  VARCHAR(64)  NOT NULL DEFAULT '',
  attribute VARCHAR(64)  NOT NULL DEFAULT '',
  op        CHAR(2)      NOT NULL DEFAULT '=',
  value     VARCHAR(253) NOT NULL DEFAULT '',
  PRIMARY KEY (id),
  KEY username (username(32))
);

CREATE TABLE IF NOT EXISTS radgroupcheck (
  id        INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
  groupname VARCHAR(64)  NOT NULL DEFAULT '',
  attribute VARCHAR(64)  NOT NULL DEFAULT '',
  op        CHAR(2)      NOT NULL DEFAULT '==',
  value     VARCHAR(253) NOT NULL DEFAULT '',
  PRIMARY KEY (id),
  KEY groupname (groupname(32))
);

CREATE TABLE IF NOT EXISTS radgroupreply (
  id        INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
  groupname VARCHAR(64)  NOT NULL DEFAULT '',
  attribute VARCHAR(64)  NOT NULL DEFAULT '',
  op        CHAR(2)      NOT NULL DEFAULT '=',
  value     VARCHAR(253) NOT NULL DEFAULT '',
  PRIMARY KEY (id),
  KEY groupname (groupname(32))
);

CREATE TABLE IF NOT EXISTS radusergroup (
  id        INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
  username  VARCHAR(64) NOT NULL DEFAULT '',
  groupname VARCHAR(64) NOT NULL DEFAULT '',
  priority  INT(11)     NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  KEY username (username(32))
);

CREATE TABLE IF NOT EXISTS radpostauth (
  id       INT(11)     NOT NULL AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL DEFAULT '',
  pass     VARCHAR(64) NOT NULL DEFAULT '',
  reply    VARCHAR(32) NOT NULL DEFAULT '',
  authdate TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  class    VARCHAR(64) DEFAULT NULL,
  PRIMARY KEY (id),
  KEY username (username),
  KEY class (class)
);

-- Contabilidad de sesiones Wi-Fi (la llena FreeRADIUS con lo que informa el router)
CREATE TABLE IF NOT EXISTS radacct (
  radacctid           BIGINT(21)   NOT NULL AUTO_INCREMENT,
  acctsessionid       VARCHAR(64)  NOT NULL DEFAULT '',
  acctuniqueid        VARCHAR(32)  NOT NULL DEFAULT '',
  username            VARCHAR(64)  NOT NULL DEFAULT '',
  realm               VARCHAR(64)  DEFAULT '',
  nasipaddress        VARCHAR(15)  NOT NULL DEFAULT '',
  nasportid           VARCHAR(32)  DEFAULT NULL,
  nasporttype         VARCHAR(32)  DEFAULT NULL,
  acctstarttime       DATETIME     NULL DEFAULT NULL,
  acctupdatetime      DATETIME     NULL DEFAULT NULL,
  acctstoptime        DATETIME     NULL DEFAULT NULL,
  acctinterval        INT(12)      DEFAULT NULL,
  acctsessiontime     INT(12) UNSIGNED DEFAULT NULL,
  acctauthentic       VARCHAR(32)  DEFAULT NULL,
  connectinfo_start   VARCHAR(128) DEFAULT NULL,
  connectinfo_stop    VARCHAR(128) DEFAULT NULL,
  acctinputoctets     BIGINT(20)   DEFAULT NULL,
  acctoutputoctets    BIGINT(20)   DEFAULT NULL,
  calledstationid     VARCHAR(50)  NOT NULL DEFAULT '',
  callingstationid    VARCHAR(50)  NOT NULL DEFAULT '',
  acctterminatecause  VARCHAR(32)  NOT NULL DEFAULT '',
  servicetype         VARCHAR(32)  DEFAULT NULL,
  framedprotocol      VARCHAR(32)  DEFAULT NULL,
  framedipaddress     VARCHAR(15)  NOT NULL DEFAULT '',
  framedipv6address   VARCHAR(45)  NOT NULL DEFAULT '',
  framedipv6prefix    VARCHAR(45)  NOT NULL DEFAULT '',
  framedinterfaceid   VARCHAR(44)  NOT NULL DEFAULT '',
  delegatedipv6prefix VARCHAR(45)  NOT NULL DEFAULT '',
  class               VARCHAR(64)  DEFAULT NULL,
  PRIMARY KEY (radacctid),
  UNIQUE KEY acctuniqueid (acctuniqueid),
  KEY username (username),
  KEY framedipaddress (framedipaddress),
  KEY acctsessionid (acctsessionid),
  KEY acctsessiontime (acctsessiontime),
  KEY acctstarttime (acctstarttime),
  KEY acctinterval (acctinterval),
  KEY acctstoptime (acctstoptime),
  KEY nasipaddress (nasipaddress),
  KEY class (class)
);

-- Equipos autorizados a consultar a FreeRADIUS (opcional: también se pueden
-- declarar en /etc/raddb/clients.conf)
CREATE TABLE IF NOT EXISTS nas (
  id          INT(10)      NOT NULL AUTO_INCREMENT,
  nasname     VARCHAR(128) NOT NULL,
  shortname   VARCHAR(32),
  type        VARCHAR(30)  DEFAULT 'other',
  ports       INT(5),
  secret      VARCHAR(60)  DEFAULT 'secret' NOT NULL,
  server      VARCHAR(64),
  community   VARCHAR(50),
  description VARCHAR(200) DEFAULT 'RADIUS Client',
  PRIMARY KEY (id),
  KEY nasname (nasname)
);

-- ========== 3. DATOS INICIALES ==========
-- Perfiles: los administradores tienen sesiones Wi-Fi más largas que los usuarios
INSERT INTO radgroupreply (groupname, attribute, op, value) VALUES
('administradores', 'Session-Timeout', ':=', '28800'),
('usuarios',        'Session-Timeout', ':=', '3600');

-- Credenciales Wi-Fi: usuario = cédula; contraseña = la misma de la aplicación,
-- guardada como NT-Password (el protocolo MSCHAPv2 no admite bcrypt).
INSERT INTO radcheck (username, attribute, op, value) VALUES
('0107482689', 'NT-Password', ':=', '9D3D83C824A9C4F521FD73260CA29875'),
('0107065617', 'NT-Password', ':=', '0D04D1A4FDD4E8E2270B852A6EE7E5D1'),
('0107359804', 'NT-Password', ':=', 'EA07E9B963F9425D5870C55D4D5735C5'),
('0151229044', 'NT-Password', ':=', 'D1C729DCA9605D61FA3FBBF92A98C411'),
('0150321735', 'NT-Password', ':=', 'AB4862B8E107EAF3B9112428AC27D492');

INSERT INTO radusergroup (username, groupname, priority) VALUES
('0107482689', 'administradores', 1),
('0107065617', 'usuarios', 1),
('0107359804', 'usuarios', 1),
('0151229044', 'usuarios', 1),
('0150321735', 'usuarios', 1);

-- ========== 4. PERMISOS DE LA APLICACIÓN ==========
-- usuariotec solo puede escribir las credenciales y leer los intentos de conexión.
GRANT SELECT, INSERT, UPDATE, DELETE ON radius.radcheck     TO 'usuariotec'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON radius.radusergroup TO 'usuariotec'@'localhost';
GRANT SELECT                         ON radius.radpostauth  TO 'usuariotec'@'localhost';
SHOW GRANTS FOR 'usuariotec'@'localhost';

-- ========== 5. USUARIO DE FREERADIUS (solo en el servidor Rocky Linux) ==========
-- Descomente y cambie la contraseña; la misma va en /etc/raddb/mods-available/sql.
-- CREATE USER 'radius_srv'@'localhost' IDENTIFIED BY 'Cambiar_Clave_Radius_2026*';
-- GRANT SELECT ON radius.radcheck      TO 'radius_srv'@'localhost';
-- GRANT SELECT ON radius.radreply      TO 'radius_srv'@'localhost';
-- GRANT SELECT ON radius.radgroupcheck TO 'radius_srv'@'localhost';
-- GRANT SELECT ON radius.radgroupreply TO 'radius_srv'@'localhost';
-- GRANT SELECT ON radius.radusergroup  TO 'radius_srv'@'localhost';
-- GRANT SELECT, INSERT, UPDATE ON radius.radacct     TO 'radius_srv'@'localhost';
-- GRANT SELECT, INSERT         ON radius.radpostauth TO 'radius_srv'@'localhost';
-- GRANT SELECT                 ON radius.nas         TO 'radius_srv'@'localhost';
