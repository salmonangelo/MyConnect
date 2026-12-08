CREATE DATABASE IF NOT EXISTS `myconnect`;
CREATE DATABASE IF NOT EXISTS `myconnect_test`;
GRANT ALL PRIVILEGES ON `myconnect`.* TO 'myconnect'@'%';
GRANT ALL PRIVILEGES ON `myconnect_test`.* TO 'myconnect'@'%';
FLUSH PRIVILEGES;
