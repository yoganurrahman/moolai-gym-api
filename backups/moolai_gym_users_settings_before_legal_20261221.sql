-- MySQL dump 10.13  Distrib 9.7.1, for macos26.4 (arm64)
--
-- Host: localhost    Database: moolai_gym
-- ------------------------------------------------------
-- Server version	9.7.1

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;
SET @MYSQLDUMP_TEMP_LOG_BIN = @@SESSION.SQL_LOG_BIN;
SET @@SESSION.SQL_LOG_BIN= 0;

--
-- GTID state at the beginning of the backup 
--

SET @@GLOBAL.GTID_PURGED=/*!80000 '+'*/ 'e561258c-746d-11f1-8df9-e9f40c5fb980:1-107857';

--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `email` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `password` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `avatar` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `date_of_birth` date DEFAULT NULL,
  `gender` enum('male','female') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `address` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `emergency_contact_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `emergency_contact_phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `health_notes` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `role_id` int DEFAULT NULL,
  `default_branch_id` int DEFAULT NULL COMMENT 'Default cabang user (staff/admin untuk CMS, member untuk preferensi)',
  `is_active` tinyint(1) DEFAULT '1',
  `pin` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `has_pin` tinyint(1) DEFAULT '0',
  `pin_version` int DEFAULT '1',
  `failed_pin_attempts` int DEFAULT '0',
  `pin_locked_until` datetime DEFAULT NULL,
  `token_version` int DEFAULT '1',
  `failed_login_attempts` int DEFAULT '0',
  `locked_until` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `face_consent_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`),
  KEY `idx_users_email` (`email`),
  KEY `idx_users_role_id` (`role_id`),
  KEY `idx_users_branch` (`default_branch_id`),
  CONSTRAINT `users_branch_fk` FOREIGN KEY (`default_branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL,
  CONSTRAINT `users_ibfk_1` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=31 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `users`
--

LOCK TABLES `users` WRITE;
/*!40000 ALTER TABLE `users` DISABLE KEYS */;
INSERT INTO `users` VALUES (1,'Super Admin','superadmin@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567890',NULL,NULL,NULL,NULL,NULL,NULL,NULL,1,1,1,'$2b$12$0CptbPZCh8D/270Q60rCH.FZmW6Os..0RRAU5enP29Thy1i0wgtI6',1,1,0,NULL,199,0,NULL,'2026-01-29 13:19:04','2026-12-21 13:47:41',NULL),(2,'Admin Gym','admin@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567891',NULL,NULL,NULL,NULL,NULL,NULL,NULL,2,1,1,'$2b$12$0CptbPZCh8D/270Q60rCH.FZmW6Os..0RRAU5enP29Thy1i0wgtI6',1,1,0,NULL,29,0,NULL,'2026-01-29 13:19:04','2026-12-21 12:03:18',NULL),(3,'Staff Kasir','staff@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567892',NULL,NULL,NULL,NULL,NULL,NULL,NULL,5,1,1,'$2b$12$0CptbPZCh8D/270Q60rCH.FZmW6Os..0RRAU5enP29Thy1i0wgtI6',1,1,0,NULL,45,0,NULL,'2026-01-29 13:19:04','2026-12-21 14:09:18',NULL),(4,'Member User','member@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567893',NULL,NULL,NULL,NULL,NULL,NULL,NULL,3,NULL,1,NULL,1,1,0,NULL,19,0,NULL,'2026-01-29 13:19:04','2026-12-21 12:03:19',NULL),(5,'Coach Eko','trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567894',NULL,NULL,NULL,NULL,NULL,NULL,NULL,4,2,1,NULL,1,1,0,NULL,10,0,NULL,'2026-01-29 13:19:04','2026-12-19 15:36:19',NULL),(6,'Budi Santoso','budi.santoso@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567001',NULL,'1990-05-15','male','Jl. Merdeka No. 45, Jakarta Selatan',NULL,NULL,NULL,3,2,1,NULL,1,1,0,NULL,3,0,NULL,'2026-01-29 13:19:05','2026-12-20 11:28:18',NULL),(7,'Siti Rahayu','siti.rahayu@email.com','$2b$12$CUuIwB9SavxTy2VZciI2ju/.z3UWPEe6y2pRl08FbElbr4UmaG5QG','081234567002',NULL,'1988-08-22','female','Jl. Sudirman No. 100, Jakarta Pusat',NULL,NULL,NULL,3,1,1,NULL,1,1,0,NULL,55,0,NULL,'2026-01-29 13:19:05','2026-02-12 10:46:18',NULL),(8,'Andi Wijaya','andi.wijaya@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567003',NULL,'1995-03-10','male','Jl. Gatot Subroto No. 50, Jakarta Selatan',NULL,NULL,NULL,3,2,1,NULL,1,1,0,NULL,4,0,NULL,'2026-01-29 13:19:05','2026-12-20 11:28:41',NULL),(9,'Dewi Lestari','dewi.lestari@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567004',NULL,'1992-12-01','female','Jl. Ahmad Yani No. 75, Jakarta Timur',NULL,NULL,NULL,3,NULL,1,NULL,1,1,0,NULL,2,0,NULL,'2026-01-29 13:19:05','2026-12-19 17:02:50',NULL),(10,'Rudi Hermawan','rudi.hermawan@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567005',NULL,'1985-07-20','male','Jl. Thamrin No. 30, Jakarta Pusat',NULL,NULL,NULL,3,NULL,1,NULL,1,1,0,NULL,1,0,NULL,'2026-01-29 13:19:05','2026-02-11 16:40:20',NULL),(11,'Coach Maya','maya.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567006',NULL,'1991-04-18','female','Jl. Kemang Raya No. 10, Jakarta Selatan',NULL,NULL,NULL,4,1,1,NULL,1,1,0,NULL,25,0,NULL,'2026-01-29 13:19:05','2026-12-19 21:13:41',NULL),(12,'Lisa Permata','lisa.permata@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081355556666',NULL,NULL,NULL,NULL,NULL,NULL,NULL,3,NULL,1,NULL,0,1,0,NULL,1,0,NULL,'2026-01-20 11:00:00','2026-02-10 14:01:59',NULL),(22,'Yoga Nurrahman','yoga.nurrahman@outlook.com','$2b$12$7NzxKLbNHA4foQrftVX4CuTpHwhcjDQW0m/FlWBHcl00okghPk4MG','08570188846',NULL,NULL,NULL,'Jl. Panglima Polim Blok A No.6, RT.003/RW.005, Poris Plawad Utara, Kec. Cipondoh, Kota Tangerang, Banten 15141, Indonesia, Poris Plawad Utara, Kecamatan Cipondoh, Kota Tangerang, Banten, 15141',NULL,NULL,NULL,3,1,1,NULL,0,1,0,NULL,149,0,NULL,'2026-02-11 10:22:13','2026-12-21 14:12:04','2026-12-21 01:42:07'),(25,'Coach Raka Pratama','raka.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567101',NULL,NULL,'male',NULL,NULL,NULL,NULL,4,1,1,NULL,0,1,0,NULL,4,0,NULL,'2026-12-20 13:29:14','2026-12-20 21:45:45',NULL),(26,'Coach Sinta Dewi','sinta.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567102',NULL,NULL,'female',NULL,NULL,NULL,NULL,4,2,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL),(27,'Coach Dimas Saputra','dimas.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567103',NULL,NULL,'male',NULL,NULL,NULL,NULL,4,3,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL),(28,'Coach Laras Anindya','laras.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567104',NULL,NULL,'female',NULL,NULL,NULL,NULL,4,1,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL),(29,'Coach Bayu Hartono','bayu.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567105',NULL,NULL,'male',NULL,NULL,NULL,NULL,4,3,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL);
/*!40000 ALTER TABLE `users` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `settings`
--

DROP TABLE IF EXISTS `settings`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `settings` (
  `id` int NOT NULL AUTO_INCREMENT,
  `key` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `value` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `type` enum('string','number','boolean','json') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'string',
  `description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `key` (`key`)
) ENGINE=InnoDB AUTO_INCREMENT=24 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `settings`
--

LOCK TABLES `settings` WRITE;
/*!40000 ALTER TABLE `settings` DISABLE KEYS */;
INSERT INTO `settings` VALUES (1,'gym_name','Moolai Gym','string','Nama gym','2026-01-29 13:19:05',NULL),(2,'gym_address','Jl. Contoh No. 123, Jakarta','string','Alamat gym','2026-01-29 13:19:05',NULL),(3,'gym_phone','021-1234567','string','Nomor telepon gym','2026-01-29 13:19:05',NULL),(4,'gym_email','info@moolaigym.com','string','Email gym','2026-01-29 13:19:05',NULL),(5,'tax_enabled','true','boolean','Aktifkan pajak','2026-01-29 13:19:05','2026-02-08 23:21:51'),(6,'tax_name','PPN','string','Nama pajak','2026-01-29 13:19:05',NULL),(7,'tax_percentage','11','number','Persentase pajak','2026-01-29 13:19:05',NULL),(8,'service_charge_enabled','true','boolean','Aktifkan service charge','2026-01-29 13:19:05','2026-02-08 23:10:05'),(9,'service_charge_percentage','5','number','Persentase service charge','2026-01-29 13:19:05',NULL),(10,'checkin_cooldown_minutes','1','number','Jeda minimal antar check-in (menit)','2026-01-29 13:19:05','2026-12-21 06:05:38'),(11,'class_booking_advance_days','7','number','Booking kelas maksimal H-berapa','2026-01-29 13:19:05',NULL),(12,'class_cancel_hours','1','number','Minimal jam sebelum kelas untuk cancel','2026-01-29 13:19:05','2026-02-11 18:11:12'),(13,'pt_booking_advance_days','14','number','Booking PT maksimal H-berapa','2026-01-29 13:19:05',NULL),(14,'pt_cancel_hours','2','number','Minimal jam sebelum PT untuk cancel','2026-01-29 13:19:05','2026-02-12 18:20:34'),(15,'subscription_retry_days','3','number','Berapa hari retry jika pembayaran gagal','2026-01-29 13:19:05',NULL),(16,'subscription_retry_count','3','number','Berapa kali retry pembayaran','2026-01-29 13:19:05',NULL),(17,'class_checkin_before_minutes','30','number','Boleh check-in kelas berapa menit sebelum mulai (0 = sepanjang hari)','2026-02-16 10:19:22','2026-12-21 00:07:25'),(18,'pt_checkin_before_minutes','30','number','Boleh check-in PT berapa menit sebelum mulai (0 = sepanjang hari)','2026-02-16 10:38:28','2026-12-21 00:07:25'),(20,'max_freeze_days','30','number','Maksimal total hari freeze per membership (kumulatif, 0 = tanpa batas)','2026-12-20 23:14:59',NULL),(21,'face_match_threshold','0.40','number','Ambang kemiripan wajah untuk kiosk (cosine SFace, 0-1)','2026-12-21 00:56:35',NULL),(22,'face_cctv_threshold','0.45','number','Ambang kemiripan wajah untuk CCTV (cosine SFace, 0-1)','2026-12-21 00:56:35',NULL),(23,'face_gallery_version','2','number','Versi galeri wajah (naik setiap daftar/hapus wajah, untuk invalidasi cache)','2026-12-21 00:56:35','2026-12-21 01:42:07');
/*!40000 ALTER TABLE `settings` ENABLE KEYS */;
UNLOCK TABLES;
SET @@SESSION.SQL_LOG_BIN = @MYSQLDUMP_TEMP_LOG_BIN;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-21 14:20:21
