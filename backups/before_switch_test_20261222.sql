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

--
-- Table structure for table `audit_logs`
--

DROP TABLE IF EXISTS `audit_logs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `audit_logs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `source` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'request',
  `branch_id` int DEFAULT NULL COMMENT 'Cabang tempat aksi dilakukan',
  `table_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `record_id` int DEFAULT NULL,
  `action` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `method` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `path` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `status_code` smallint DEFAULT NULL,
  `summary` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `user_id` int DEFAULT NULL,
  `user_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `role_name` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `old_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
  `new_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
  `request_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `ip_address` varchar(45) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `user_agent` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_audit_table` (`table_name`,`record_id`),
  KEY `idx_audit_user` (`user_id`),
  KEY `idx_audit_branch` (`branch_id`),
  KEY `idx_audit_created` (`created_at`),
  KEY `idx_audit_user_created` (`user_id`,`created_at`),
  KEY `idx_audit_record` (`table_name`,`record_id`),
  CONSTRAINT `audit_logs_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL,
  CONSTRAINT `audit_logs_chk_1` CHECK (json_valid(`old_data`)),
  CONSTRAINT `audit_logs_chk_2` CHECK (json_valid(`new_data`))
) ENGINE=InnoDB AUTO_INCREMENT=146 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `audit_logs`
--

LOCK TABLES `audit_logs` WRITE;
/*!40000 ALTER TABLE `audit_logs` DISABLE KEYS */;
INSERT INTO `audit_logs` VALUES (1,'request',1,'transactions',NULL,'create','POST','/api/member/transactions/checkout','failed',400,'Tambah transaksi ‚Äî GAGAL: Promo \'Bonus Belanja Akhir Tahun\' tidak bisa dipakai bersama promo \'PT Starter Pack\' pada PT 20 Sessions (promo \'PT Starter Pack\' tidak bisa digabung)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"items\": [{\"item_type\": \"pt_package\", \"item_id\": 4, \"quantity\": 1, \"trainer_id\": 5}], \"promo_ids\": [20, 23], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:40:05'),(2,'request',1,'transactions',1,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi TRX-JKT-20261221134012-2F2B',22,'Yoga Nurrahman','member',NULL,'{\"id\": 1, \"branch_id\": 1, \"transaction_code\": \"TRX-JKT-20261221134012-2F2B\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 3500000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 150000, \"subtotal_after_discount\": 3350000, \"tax_percentage\": 11, \"tax_amount\": 368500, \"service_charge_percentage\": 5, \"service_charge_amount\": 167500, \"grand_total\": 3886000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": \"[20]\", \"promo_discount\": 150000, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": \"{\\\"promos\\\": [{\\\"id\\\": 20, \\\"name\\\": \\\"PT Starter Pack\\\", \\\"amount\\\": 150000.0}], \\\"vouchers\\\": []}\", \"notes\": \"Self-checkout\", \"created_at\": \"2026-12-21T13:40:12\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null}','{\"items\": [{\"item_type\": \"pt_package\", \"item_id\": 4, \"quantity\": 1, \"trainer_id\": 5}], \"promo_ids\": [20], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:40:12'),(3,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:42:06'),(4,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:42:10'),(5,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:46:12'),(6,'auth',NULL,'users',3,'login','POST','/auth/login','success',200,'Login (staff@moolaigym.com)',3,'Staff Kasir','staff',NULL,NULL,'{\"email\": \"staff@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:46:16'),(7,'request',1,'transactions',2,'create','POST','/api/cms/transactions/checkout','success',200,'Tambah transaksi TRX-JKT-20261221134657-26F9',3,'Staff Kasir','staff',NULL,'{\"id\": 2, \"branch_id\": 1, \"transaction_code\": \"TRX-JKT-20261221134657-26F9\", \"user_id\": null, \"staff_id\": 3, \"customer_name\": \"Walk-in Customer\", \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 924000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 100000, \"subtotal_after_discount\": 824000, \"tax_percentage\": 11, \"tax_amount\": 90640, \"service_charge_percentage\": 5, \"service_charge_amount\": 41200, \"grand_total\": 955840, \"payment_method\": \"cash\", \"payment_status\": \"paid\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"paid_amount\": 955840, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"change_amount\": 0, \"paid_at\": \"2026-12-21T13:46:58\", \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": \"[\\\"AKHIRTAHUN25K\\\", \\\"SUPLEMEN15\\\"]\", \"voucher_discount\": 100000, \"discount_breakdown\": \"{\\\"promos\\\": [], \\\"vouchers\\\": [{\\\"id\\\": 11, \\\"code\\\": \\\"AKHIRTAHUN25K\\\", \\\"amount\\\": 25000.0}, {\\\"id\\\": 14, \\\"code\\\": \\\"SUPLEMEN15\\\", \\\"amount\\\": 75000.0}]}\", \"notes\": \"\\n[PAID-CASH] by staff #3 - Tunai di kasir\", \"created_at\": \"2026-12-21T13:46:58\", \"updated_at\": \"2026-12-21T13:46:58\", \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": 3, \"approved_at\": \"2026-12-21T13:46:58\"}','{\"items\": [{\"item_type\": \"product\", \"item_id\": 2, \"quantity\": 2}, {\"item_type\": \"product\", \"item_id\": 14, \"quantity\": 3}, {\"item_type\": \"product\", \"item_id\": 13, \"quantity\": 2}, {\"item_type\": \"product\", \"item_id\": 11, \"quantity\": 1}], \"payment_method\": \"cash\", \"customer_name\": \"Walk-in Customer\", \"voucher_codes\": [\"AKHIRTAHUN25K\", \"SUPLEMEN15\"], \"pin\": \"***\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:46:58'),(8,'request',1,'transactions',1,'approve-payment','POST','/api/cms/transactions/1/approve-payment','success',200,'Setujui pembayaran transaksi TRX-JKT-20261221134012-2F2B ‚Äî approved_at: - ‚Üí 2026-12-21T13:47:13, approved_by: - ‚Üí 3, notes: Self-checkout ‚Üí Self-checkout\n[APPROVED] by staff #3, +3 lainnya',3,'Staff Kasir','staff','{\"approved_at\": null, \"approved_by\": null, \"notes\": \"Self-checkout\", \"paid_amount\": 0, \"paid_at\": null, \"payment_status\": \"pending\"}','{\"approved_at\": \"2026-12-21T13:47:13\", \"approved_by\": 3, \"notes\": \"Self-checkout\\n[APPROVED] by staff #3\", \"paid_amount\": 3886000, \"paid_at\": \"2026-12-21T13:47:13\", \"payment_status\": \"paid\"}','{\"pin\": \"***\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:47:13'),(9,'auth',NULL,'users',3,'logout','POST','/auth/logout','success',200,'Logout',3,'Staff Kasir','staff',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:47:25'),(10,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:47:28'),(11,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:47:42'),(12,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:47:47'),(13,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:48:29'),(14,'auth',NULL,'users',3,'login','POST','/auth/login','success',200,'Login (staff@moolaigym.com)',3,'Staff Kasir','staff',NULL,NULL,'{\"email\": \"staff@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:48:33'),(15,'auth',NULL,'users',3,'logout','POST','/auth/logout','success',200,'Logout',3,'Staff Kasir','staff',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:56:54'),(16,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 13:56:58'),(17,'request',1,'pt_bookings',1,'create','POST','/api/member/pt/book','success',200,'Tambah booking PT #1',22,'Yoga Nurrahman','member',NULL,'{\"id\": 1, \"branch_id\": 1, \"member_pt_session_id\": 1, \"user_id\": 22, \"trainer_id\": 5, \"booking_date\": \"2026-12-21\", \"start_time\": \"15:00:00\", \"end_time\": \"16:00:00\", \"status\": \"booked\", \"notes\": null, \"cancelled_at\": null, \"cancellation_reason\": null, \"attended_at\": null, \"arrived_at\": null, \"completed_by\": null, \"created_at\": \"2026-12-21T14:00:29\", \"updated_at\": null}','{\"pt_session_id\": 1, \"trainer_id\": 5, \"booking_date\": \"2026-12-21\", \"start_time\": \"15:00\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:00:29'),(18,'request',1,'pt_bookings',2,'create','POST','/api/member/pt/book','success',200,'Tambah booking PT #2',22,'Yoga Nurrahman','member',NULL,'{\"id\": 2, \"branch_id\": 1, \"member_pt_session_id\": 1, \"user_id\": 22, \"trainer_id\": 5, \"booking_date\": \"2026-12-24\", \"start_time\": \"07:00:00\", \"end_time\": \"08:00:00\", \"status\": \"booked\", \"notes\": null, \"cancelled_at\": null, \"cancellation_reason\": null, \"attended_at\": null, \"arrived_at\": null, \"completed_by\": null, \"created_at\": \"2026-12-21T14:01:00\", \"updated_at\": null}','{\"pt_session_id\": 1, \"trainer_id\": 5, \"booking_date\": \"2026-12-24\", \"start_time\": \"07:00\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:01:00'),(19,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:01:53'),(20,'auth',NULL,'users',3,'login','POST','/auth/login','success',200,'Login (staff@moolaigym.com)',3,'Staff Kasir','staff',NULL,NULL,'{\"email\": \"staff@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:01:59'),(21,'auth',NULL,'users',3,'logout','POST','/auth/logout','success',200,'Logout',3,'Staff Kasir','staff',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:09:19'),(22,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:12:04'),(23,'request',NULL,NULL,NULL,'terms','PUT','/api/cms/legal/terms','failed',401,'Terms ‚Äî GAGAL: Not authenticated',NULL,NULL,NULL,NULL,NULL,'{\"html\": \"x\"}','127.0.0.1','curl/8.7.1','2026-12-21 14:21:52'),(24,'auth',NULL,'users',NULL,'register','POST','/auth/register/verify','failed',400,'Daftar akun (a@b.co) ‚Äî Setujui Syarat & Ketentuan dan Disclaimer terlebih dahulu',NULL,NULL,NULL,NULL,NULL,'{\"email\": \"a@b.co\"}','127.0.0.1','curl/8.7.1','2026-12-21 14:21:52'),(25,'request',NULL,NULL,NULL,'terms','PUT','/api/cms/legal/terms','failed',403,'Terms ‚Äî GAGAL: Anda tidak memiliki akses untuk operasi ini',2,'Admin Gym','admin',NULL,NULL,'{\"html\": \"x\"}','127.0.0.1','curl/8.7.1','2026-12-21 14:24:12'),(26,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:36:20'),(27,'auth',NULL,'users',3,'login','POST','/auth/login','success',200,'Login (staff@moolaigym.com)',3,'Staff Kasir','staff',NULL,NULL,'{\"email\": \"staff@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:36:56'),(28,'auth',NULL,'users',3,'logout','POST','/auth/logout','success',200,'Logout',3,'Staff Kasir','staff',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:37:00'),(29,'auth',NULL,'users',3,'login','POST','/auth/login','success',200,'Login (staff@moolaigym.com)',3,'Staff Kasir','staff',NULL,NULL,'{\"email\": \"staff@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:44:37'),(30,'auth',NULL,'users',3,'logout','POST','/auth/logout','success',200,'Logout',3,'Staff Kasir','staff',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:44:44'),(31,'auth',NULL,'users',3,'login','POST','/auth/login','success',200,'Login (staff@moolaigym.com)',3,'Staff Kasir','staff',NULL,NULL,'{\"email\": \"staff@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:44:50'),(32,'auth',NULL,'users',3,'logout','POST','/auth/logout','success',200,'Logout',3,'Staff Kasir','staff',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:45:15'),(33,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 14:45:21'),(34,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:41:04'),(35,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:41:10'),(36,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:50:10'),(37,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:50:14'),(38,'request',2,'users',22,'update','PUT','/auth/me/default-branch','success',200,'Ubah cabang default Yoga Nurrahman ‚Äî default_branch_id: 1 ‚Üí 2',22,'Yoga Nurrahman','member','{\"default_branch_id\": 1}','{\"default_branch_id\": 2}','{\"branch_id\": 2}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:53:29'),(39,'request',1,'users',22,'update','PUT','/auth/me/default-branch','success',200,'Ubah cabang default Yoga Nurrahman ‚Äî default_branch_id: 2 ‚Üí 1',22,'Yoga Nurrahman','member','{\"default_branch_id\": 2}','{\"default_branch_id\": 1}','{\"branch_id\": 1}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:53:52'),(40,'request',1,'users',22,'update','PUT','/auth/me/default-branch','success',200,'Ubah cabang default Yoga Nurrahman',22,'Yoga Nurrahman','member',NULL,NULL,'{\"branch_id\": 1}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:53:55'),(41,'request',2,'users',22,'update','PUT','/auth/me/default-branch','success',200,'Ubah cabang default Yoga Nurrahman ‚Äî default_branch_id: 1 ‚Üí 2',22,'Yoga Nurrahman','member','{\"default_branch_id\": 1}','{\"default_branch_id\": 2}','{\"branch_id\": 2}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:54:03'),(42,'request',1,'users',22,'update','PUT','/auth/me/default-branch','success',200,'Ubah cabang default Yoga Nurrahman ‚Äî default_branch_id: 2 ‚Üí 1',22,'Yoga Nurrahman','member','{\"default_branch_id\": 2}','{\"default_branch_id\": 1}','{\"branch_id\": 1}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:54:06'),(43,'request',1,'users',22,'update','PUT','/auth/me/default-branch','success',200,'Ubah cabang default Yoga Nurrahman',22,'Yoga Nurrahman','member',NULL,NULL,'{\"branch_id\": 1}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 15:55:36'),(44,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:05:13'),(45,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:05:19'),(46,'request',NULL,NULL,NULL,'preview','POST','/api/cms/branches/closures/preview','failed',403,'Preview ‚Äî GAGAL: Anda tidak memiliki akses untuk operasi ini',2,'Admin Gym','admin',NULL,NULL,'{\"branch_id\": 3, \"start_date\": \"2027-01-04\", \"end_date\": \"2027-01-05\", \"reason\": \"Uji\"}','127.0.0.1','curl/8.7.1','2026-12-21 16:12:43'),(47,'request',NULL,NULL,NULL,'preview','POST','/api/cms/branches/closures/preview','failed',403,'Preview ‚Äî GAGAL: Anda tidak memiliki akses untuk operasi ini',2,'Admin Gym','admin',NULL,NULL,'{\"branch_id\": 3, \"start_date\": \"2027-01-05\", \"end_date\": \"2027-01-04\", \"reason\": \"Uji\"}','127.0.0.1','curl/8.7.1','2026-12-21 16:12:43'),(48,'request',1,'class_bookings',NULL,'create','POST','/api/member/classes/book','failed',400,'Tambah booking kelas ‚Äî GAGAL: Anda tidak memiliki akses kelas yang berlaku untuk kelas ini. Silakan beli class pass atau upgrade membership.',4,'Member User','member',NULL,NULL,'{\"schedule_id\": 5, \"class_date\": \"2026-12-28\"}','127.0.0.1','curl/8.7.1','2026-12-21 16:13:19'),(49,'request',1,'class_bookings',NULL,'create','POST','/api/member/classes/book','failed',409,'Tambah booking kelas ‚Äî GAGAL: Booking tidak tersedia: cabang tutup 28 Des 2026 (Uji tutup)',4,'Member User','member',NULL,NULL,'{\"schedule_id\": 5, \"class_date\": \"2026-12-28\"}','127.0.0.1','curl/8.7.1','2026-12-21 16:13:20'),(50,'request',NULL,NULL,NULL,'preview','POST','/api/cms/branches/closures/preview','success',200,'Preview',2,'Admin Gym','admin',NULL,NULL,'{\"branch_id\": null, \"start_date\": \"2027-03-20\", \"end_date\": \"2027-03-21\", \"reason\": \"Uji\"}','127.0.0.1','curl/8.7.1','2026-12-21 16:33:56'),(51,'request',NULL,NULL,NULL,'preview','POST','/api/cms/branches/closures/preview','failed',403,'Preview ‚Äî GAGAL: Anda tidak memiliki akses untuk operasi ini',3,'Staff Kasir','staff',NULL,NULL,'{\"branch_id\": null, \"start_date\": \"2027-03-20\", \"end_date\": \"2027-03-21\", \"reason\": \"Uji\"}','127.0.0.1','curl/8.7.1','2026-12-21 16:33:56'),(52,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:49:30'),(53,'auth',NULL,'users',11,'login','POST','/auth/login','success',200,'Login (maya.trainer@moolaigym.com)',11,'Coach Maya','trainer',NULL,NULL,'{\"email\": \"maya.trainer@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:49:39'),(54,'auth',NULL,'users',11,'logout','POST','/auth/logout','success',200,'Logout',11,'Coach Maya','trainer',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:50:30'),(55,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:50:34'),(56,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:59:47'),(57,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 16:59:51'),(58,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:33:51'),(59,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:33:57'),(60,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:41:06'),(61,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:58:18'),(62,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:58:25'),(63,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:59:17'),(64,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 17:59:22'),(65,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 18:13:22'),(66,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 18:13:26'),(67,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 18:14:34'),(68,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 18:14:37'),(69,'request',1,'pt_bookings',1,'complete','POST','/api/cms/pt/bookings/1/complete','success',200,'Tandai selesai booking PT #1 ‚Äî attended_at: - ‚Üí 2026-12-21T18:17:40, completed_by: - ‚Üí 1, status: booked ‚Üí attended',1,'Super Admin','superadmin','{\"attended_at\": null, \"completed_by\": null, \"status\": \"booked\"}','{\"attended_at\": \"2026-12-21T18:17:40\", \"completed_by\": 1, \"status\": \"attended\"}',NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-21 18:17:40'),(70,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-21 21:52:17'),(71,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-21 21:53:00'),(72,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-21 21:55:44'),(73,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-21 21:56:05'),(74,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:17:57'),(75,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:18:05'),(76,'request',NULL,'users',22,'adjust','POST','/api/cms/points/member/22/adjust','success',200,'Adjust poin member Yoga Nurrahman ‚Äî points_balance: 0 ‚Üí 512000',1,'Super Admin','superadmin','{\"points_balance\": 0}','{\"points_balance\": 512000}','{\"delta\": 512000, \"reason\": \"Saldo Awal\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:22:04'),(77,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:44:21'),(78,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:44:27'),(79,'auth',NULL,'users',22,'logout','POST','/auth/logout','success',200,'Logout',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:49:05'),(80,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 03:49:11'),(81,'request',NULL,NULL,NULL,'rebuild','POST','/api/cms/finance/rebuild','success',200,'Rebuild',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:09:35'),(82,'request',NULL,'fin_categories',15,'update','PUT','/api/cms/finance/categories/15','failed',400,'Ubah kategori keuangan Gaji & Upah ‚Äî GAGAL: Kategori bawaan sistem tidak bisa diubah',2,'Admin Gym','admin',NULL,NULL,'{\"name\": \"Gaji\", \"kind\": \"expense\"}','127.0.0.1','curl/8.7.1','2026-12-22 05:13:12'),(83,'request',NULL,'fin_categories',57,'create','POST','/api/cms/finance/categories','success',200,'Tambah kategori keuangan Uji Kategori',2,'Admin Gym','admin',NULL,'{\"id\": 57, \"name\": \"Uji Kategori\", \"kind\": \"expense\", \"cash_flow_group\": \"operating\", \"system_key\": null, \"is_active\": 1, \"sort_order\": 100, \"created_at\": \"2026-12-22T05:13:12\"}','{\"name\": \"Uji Kategori\", \"kind\": \"expense\"}','127.0.0.1','curl/8.7.1','2026-12-22 05:13:12'),(84,'request',NULL,'fin_categories',57,'update','PUT','/api/cms/finance/categories/57','success',200,'Ubah kategori keuangan Uji Kategori ‚Äî kind: expense ‚Üí income, name: Uji Kategori ‚Üí Uji Kategori 2, sort_order: 100 ‚Üí 0',2,'Admin Gym','admin','{\"kind\": \"expense\", \"name\": \"Uji Kategori\", \"sort_order\": 100}','{\"kind\": \"income\", \"name\": \"Uji Kategori 2\", \"sort_order\": 0}','{\"name\": \"Uji Kategori 2\", \"kind\": \"income\"}','127.0.0.1','curl/8.7.1','2026-12-22 05:13:13'),(85,'request',NULL,NULL,NULL,'rebuild','POST','/api/cms/finance/rebuild','success',200,'Rebuild',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:28:22'),(86,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:33:56'),(87,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:34:54'),(88,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:49:34'),(89,'auth',NULL,'users',11,'login','POST','/auth/login','success',200,'Login (maya.trainer@moolaigym.com)',11,'Coach Maya','trainer',NULL,NULL,'{\"email\": \"maya.trainer@moolaigym.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:49:40'),(90,'auth',NULL,'users',11,'logout','POST','/auth/logout','success',200,'Logout',11,'Coach Maya','trainer',NULL,NULL,NULL,'192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:50:28'),(91,'auth',NULL,'users',1,'login','POST','/auth/login','success',200,'Login (superadmin@moolaigym.com)',1,'Super Admin','superadmin',NULL,NULL,'{\"email\": \"superadmin@moolaigym.com\"}','192.168.1.10','Dart/3.12 (dart:io)','2026-12-22 05:50:35'),(92,'request',NULL,NULL,NULL,'test','POST','/api/cms/payment-gateway/midtrans/test','success',200,'Test',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 08:56:13'),(93,'request',1,NULL,NULL,'midtrans','PUT','/api/cms/payment-gateway/midtrans','success',200,'Midtrans',1,'Super Admin','superadmin',NULL,NULL,'{\"is_production\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 08:56:16'),(94,'request',1,'transactions',3,'create','POST','/api/cms/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0001',1,'Super Admin','superadmin',NULL,'{\"id\": 3, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0001\", \"user_id\": null, \"staff_id\": 1, \"customer_name\": \"Walk-in Customer\", \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 500000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 500000, \"tax_percentage\": 11, \"tax_amount\": 55000, \"service_charge_percentage\": 5, \"service_charge_amount\": 25000, \"grand_total\": 580000, \"payment_method\": \"qris\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T08:56:34\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"product\", \"item_id\": 2, \"quantity\": 2}], \"payment_method\": \"qris\", \"customer_name\": \"Walk-in Customer\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 08:56:34'),(95,'request',1,'transactions',3,'reject-payment','POST','/api/cms/transactions/3/reject-payment','success',200,'Tolak pembayaran transaksi SI-JKT-261222-0001 ‚Äî failed_at: - ‚Üí 2026-12-22T08:59:48, failed_by: - ‚Üí 1, failure_reason: - ‚Üí salah, +2 lainnya',1,'Super Admin','superadmin','{\"failed_at\": null, \"failed_by\": null, \"failure_reason\": null, \"failure_type\": null, \"payment_status\": \"pending\"}','{\"failed_at\": \"2026-12-22T08:59:48\", \"failed_by\": 1, \"failure_reason\": \"salah\", \"failure_type\": \"rejected\", \"payment_status\": \"failed\"}','{\"reason\": \"salah\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 08:59:48'),(96,'request',1,'transactions',4,'create','POST','/api/cms/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,'{\"id\": 4, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0002\", \"user_id\": null, \"staff_id\": 1, \"customer_name\": \"Walk-in Customer\", \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 500000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 500000, \"tax_percentage\": 11, \"tax_amount\": 55000, \"service_charge_percentage\": 5, \"service_charge_amount\": 25000, \"grand_total\": 580000, \"payment_method\": \"qris\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T09:01:42\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"product\", \"item_id\": 2, \"quantity\": 2}], \"payment_method\": \"qris\", \"customer_name\": \"Walk-in Customer\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:01:42'),(97,'request',1,'transactions',4,'midtrans','POST','/api/cms/transactions/4/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:01:43'),(98,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:01:48'),(99,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:01:56'),(100,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:01:58'),(101,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:03'),(102,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:11'),(103,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:13'),(104,'request',1,'transactions',4,'midtrans','POST','/api/cms/transactions/4/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:35'),(105,'request',1,'transactions',4,'midtrans','POST','/api/cms/transactions/4/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:36'),(106,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:41'),(107,'request',1,'transactions',4,'check','POST','/api/cms/transactions/4/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0002',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:02:41'),(108,'request',1,'payment_options',2,'update','PUT','/api/cms/finance/payment-options/2','success',200,'Ubah metode bayar QRIS / VA / CC / Lainnya ‚Äî name: QRIS / VA / CC / Lainnya ‚Üí Midtrans',1,'Super Admin','superadmin','{\"name\": \"QRIS / VA / CC / Lainnya\"}','{\"name\": \"Midtrans\"}','{\"name\": \"Midtrans\", \"icon\": \"qris\", \"instructions\": null, \"default_account_id\": 4, \"show_pos\": true, \"show_member\": true, \"is_active\": true, \"sort_order\": 2, \"branch_accounts\": []}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:03:58'),(109,'request',1,'payment_options',2,'update','PUT','/api/cms/finance/payment-options/2','success',200,'Ubah metode bayar Midtrans ‚Äî icon: qris ‚Üí wallet',1,'Super Admin','superadmin','{\"icon\": \"qris\"}','{\"icon\": \"wallet\"}','{\"name\": \"Midtrans\", \"icon\": \"wallet\", \"instructions\": null, \"default_account_id\": 4, \"show_pos\": true, \"show_member\": true, \"is_active\": true, \"sort_order\": 2, \"branch_accounts\": []}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:04:19'),(110,'request',1,'transactions',4,'reject-payment','POST','/api/cms/transactions/4/reject-payment','success',200,'Tolak pembayaran transaksi SI-JKT-261222-0002 ‚Äî failed_at: - ‚Üí 2026-12-22T09:06:16, failed_by: - ‚Üí 1, failure_reason: - ‚Üí gagal, +2 lainnya',1,'Super Admin','superadmin','{\"failed_at\": null, \"failed_by\": null, \"failure_reason\": null, \"failure_type\": null, \"payment_status\": \"pending\"}','{\"failed_at\": \"2026-12-22T09:06:16\", \"failed_by\": 1, \"failure_reason\": \"gagal\", \"failure_type\": \"rejected\", \"payment_status\": \"failed\"}','{\"reason\": \"gagal\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:06:17'),(111,'request',1,'transactions',5,'create','POST','/api/cms/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,'{\"id\": 5, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0003\", \"user_id\": null, \"staff_id\": 1, \"customer_name\": \"Walk-in Customer\", \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 556000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 556000, \"tax_percentage\": 11, \"tax_amount\": 61160, \"service_charge_percentage\": 5, \"service_charge_amount\": 27800, \"grand_total\": 644960, \"payment_method\": \"qris\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T09:06:26\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"product\", \"item_id\": 2, \"quantity\": 2}, {\"item_type\": \"product\", \"item_id\": 14, \"quantity\": 2}], \"payment_method\": \"qris\", \"customer_name\": \"Walk-in Customer\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:06:26'),(112,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:06:27'),(113,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:06:32'),(114,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:09:51'),(115,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:09:57'),(116,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:10:33'),(117,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:11:21'),(118,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:11:21'),(119,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:13:54'),(120,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:13:59'),(121,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:14:05'),(122,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:14:08'),(123,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:14:14'),(124,'request',1,'transactions',5,'midtrans','POST','/api/cms/transactions/5/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:18:17'),(125,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:18:22'),(126,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:18:27'),(127,'request',1,'transactions',5,'check','POST','/api/cms/transactions/5/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0003',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:18:32'),(128,'auth',NULL,'users',1,'logout','POST','/auth/logout','success',200,'Logout',1,'Super Admin','superadmin',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:20:53'),(129,'auth',NULL,'users',22,'login','POST','/auth/login','success',200,'Login (yoga.nurrahman@outlook.com)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"email\": \"yoga.nurrahman@outlook.com\"}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:21:00'),(130,'request',1,'transactions',6,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0004',22,'Yoga Nurrahman','member',NULL,'{\"id\": 6, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0004\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 50000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 10000, \"subtotal_after_discount\": 40000, \"tax_percentage\": 11, \"tax_amount\": 4400, \"service_charge_percentage\": 5, \"service_charge_amount\": 2000, \"grand_total\": 46400, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": \"[18]\", \"promo_discount\": 10000, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": \"{\\\"promos\\\": [{\\\"id\\\": 18, \\\"name\\\": \\\"Promo Akhir Tahun\\\", \\\"amount\\\": 10000.0}], \\\"vouchers\\\": []}\", \"notes\": null, \"created_at\": \"2026-12-22T09:21:25\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 1, \"quantity\": 1}], \"promo_ids\": [18], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:21:25'),(131,'request',1,'transactions',6,'midtrans','POST','/api/member/transactions/6/midtrans','success',200,'Midtrans transaksi SI-JKT-261222-0004',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:21:53'),(132,'request',1,'transactions',6,'check','POST','/api/member/transactions/6/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0004',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:21:58'),(133,'request',1,'transactions',6,'check','POST','/api/member/transactions/6/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0004',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:22:03'),(134,'request',1,'transactions',6,'check','POST','/api/member/transactions/6/midtrans/check','success',200,'Check transaksi SI-JKT-261222-0004',22,'Yoga Nurrahman','member',NULL,NULL,NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:22:09'),(135,'request',1,'transactions',6,'cancel','POST','/api/member/transactions/6/cancel','success',200,'Batalkan transaksi SI-JKT-261222-0004 ‚Äî failed_at: - ‚Üí 2026-12-22T09:24:22, failed_by: - ‚Üí 22, failure_reason: - ‚Üí Dibatalkan oleh member, +2 lainnya',22,'Yoga Nurrahman','member','{\"failed_at\": null, \"failed_by\": null, \"failure_reason\": null, \"failure_type\": null, \"payment_status\": \"pending\"}','{\"failed_at\": \"2026-12-22T09:24:22\", \"failed_by\": 22, \"failure_reason\": \"Dibatalkan oleh member\", \"failure_type\": \"cancelled\", \"payment_status\": \"failed\"}',NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:24:22'),(136,'request',1,'transactions',7,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0005',22,'Yoga Nurrahman','member',NULL,'{\"id\": 7, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0005\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 50000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 50000, \"tax_percentage\": 11, \"tax_amount\": 5500, \"service_charge_percentage\": 5, \"service_charge_amount\": 2500, \"grand_total\": 58000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T09:24:35\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 1, \"quantity\": 1}], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:24:35'),(137,'request',1,'transactions',8,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0006',22,'Yoga Nurrahman','member',NULL,'{\"id\": 8, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0006\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 800000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 800000, \"tax_percentage\": 11, \"tax_amount\": 88000, \"service_charge_percentage\": 5, \"service_charge_amount\": 40000, \"grand_total\": 928000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T09:26:49\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 6, \"quantity\": 1}], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:26:49'),(138,'request',1,'transactions',7,'cancel','POST','/api/member/transactions/7/cancel','success',200,'Batalkan transaksi SI-JKT-261222-0005 ‚Äî failed_at: - ‚Üí 2026-12-22T09:27:01, failed_by: - ‚Üí 22, failure_reason: - ‚Üí Dibatalkan oleh member, +2 lainnya',22,'Yoga Nurrahman','member','{\"failed_at\": null, \"failed_by\": null, \"failure_reason\": null, \"failure_type\": null, \"payment_status\": \"pending\"}','{\"failed_at\": \"2026-12-22T09:27:01\", \"failed_by\": 22, \"failure_reason\": \"Dibatalkan oleh member\", \"failure_type\": \"cancelled\", \"payment_status\": \"failed\"}',NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:27:01'),(139,'request',1,'transactions',8,'cancel','POST','/api/member/transactions/8/cancel','success',200,'Batalkan transaksi SI-JKT-261222-0006 ‚Äî failed_at: - ‚Üí 2026-12-22T09:27:06, failed_by: - ‚Üí 22, failure_reason: - ‚Üí Dibatalkan oleh member, +2 lainnya',22,'Yoga Nurrahman','member','{\"failed_at\": null, \"failed_by\": null, \"failure_reason\": null, \"failure_type\": null, \"payment_status\": \"pending\"}','{\"failed_at\": \"2026-12-22T09:27:06\", \"failed_by\": 22, \"failure_reason\": \"Dibatalkan oleh member\", \"failure_type\": \"cancelled\", \"payment_status\": \"failed\"}',NULL,'192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:27:06'),(140,'request',1,'transactions',9,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0007',22,'Yoga Nurrahman','member',NULL,'{\"id\": 9, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0007\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 800000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 50000, \"subtotal_after_discount\": 750000, \"tax_percentage\": 11, \"tax_amount\": 82500, \"service_charge_percentage\": 5, \"service_charge_amount\": 37500, \"grand_total\": 870000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": \"[23]\", \"promo_discount\": 50000, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": \"{\\\"promos\\\": [{\\\"id\\\": 23, \\\"name\\\": \\\"Bonus Belanja Akhir Tahun\\\", \\\"amount\\\": 50000.0}], \\\"vouchers\\\": []}\", \"notes\": null, \"created_at\": \"2026-12-22T09:27:32\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 6, \"quantity\": 1}], \"promo_ids\": [23], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:27:32'),(141,'request',1,'transactions',NULL,'create','POST','/api/member/transactions/checkout','failed',400,'Tambah transaksi ‚Äî GAGAL: Promo \'Bonus Belanja Akhir Tahun\' sudah mencapai batas penggunaan (termasuk transaksi yang masih pending)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"items\": [{\"item_type\": \"membership\", \"item_id\": 5, \"quantity\": 1}], \"promo_ids\": [23], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:30:41'),(142,'request',1,'transactions',10,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0008',22,'Yoga Nurrahman','member',NULL,'{\"id\": 10, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0008\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 1000000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 200000, \"subtotal_after_discount\": 800000, \"tax_percentage\": 11, \"tax_amount\": 88000, \"service_charge_percentage\": 5, \"service_charge_amount\": 40000, \"grand_total\": 928000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": \"[18]\", \"promo_discount\": 200000, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": \"{\\\"promos\\\": [{\\\"id\\\": 18, \\\"name\\\": \\\"Promo Akhir Tahun\\\", \\\"amount\\\": 200000.0}], \\\"vouchers\\\": []}\", \"notes\": null, \"created_at\": \"2026-12-22T09:30:47\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 5, \"quantity\": 1}], \"promo_ids\": [18], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:30:47'),(143,'request',1,'transactions',NULL,'create','POST','/api/member/transactions/checkout','failed',400,'Tambah transaksi ‚Äî GAGAL: Promo \'Promo Akhir Tahun\' sudah mencapai batas penggunaan (termasuk transaksi yang masih pending)',22,'Yoga Nurrahman','member',NULL,NULL,'{\"items\": [{\"item_type\": \"membership\", \"item_id\": 1, \"quantity\": 1}], \"promo_ids\": [18], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:31:45'),(144,'request',1,'transactions',11,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0009',22,'Yoga Nurrahman','member',NULL,'{\"id\": 11, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0009\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 50000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 50000, \"tax_percentage\": 11, \"tax_amount\": 5500, \"service_charge_percentage\": 5, \"service_charge_amount\": 2500, \"grand_total\": 58000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T09:31:50\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 1, \"quantity\": 1}], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:31:50'),(145,'request',1,'transactions',12,'create','POST','/api/member/transactions/checkout','success',200,'Tambah transaksi SI-JKT-261222-0010',22,'Yoga Nurrahman','member',NULL,'{\"id\": 12, \"branch_id\": 1, \"transaction_code\": \"SI-JKT-261222-0010\", \"user_id\": 22, \"staff_id\": null, \"customer_name\": null, \"customer_phone\": null, \"customer_email\": null, \"subtotal\": 50000, \"discount_type\": null, \"discount_value\": 0, \"discount_amount\": 0, \"subtotal_after_discount\": 50000, \"tax_percentage\": 11, \"tax_amount\": 5500, \"service_charge_percentage\": 5, \"service_charge_amount\": 2500, \"grand_total\": 58000, \"payment_method\": \"cash\", \"payment_status\": \"pending\", \"failure_type\": null, \"failure_reason\": null, \"failed_at\": null, \"failed_by\": null, \"paid_amount\": 0, \"refund_amount\": null, \"refunded_at\": null, \"refunded_by\": null, \"refund_reason\": null, \"change_amount\": 0, \"paid_at\": null, \"promo_ids\": null, \"promo_discount\": 0, \"voucher_codes\": null, \"voucher_discount\": 0, \"discount_breakdown\": null, \"notes\": null, \"created_at\": \"2026-12-22T09:33:19\", \"updated_at\": null, \"payment_proof\": null, \"payment_submitted_at\": null, \"approved_by\": null, \"approved_at\": null, \"points_used\": 0, \"points_discount\": 0, \"points_earned\": 0}','{\"items\": [{\"item_type\": \"membership\", \"item_id\": 1, \"quantity\": 1}], \"payment_method\": \"cash\", \"auto_renew\": false}','192.168.1.57','Dart/3.12 (dart:io)','2026-12-22 09:33:19');
/*!40000 ALTER TABLE `audit_logs` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `branch_cameras`
--

DROP TABLE IF EXISTS `branch_cameras`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `branch_cameras` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `ip_address` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `port` int NOT NULL DEFAULT '554',
  `username` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `password` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `stream_path` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'stream2',
  `zone` enum('entrance','exit','studio') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'entrance',
  `room` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Untuk zone studio: cocokkan dengan class_schedules.room',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_branch_cameras_branch` (`branch_id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `branch_cameras`
--

LOCK TABLES `branch_cameras` WRITE;
/*!40000 ALTER TABLE `branch_cameras` DISABLE KEYS */;
INSERT INTO `branch_cameras` VALUES (1,1,'Kamera Pintu Masuk','192.168.1.4',554,'miyuki','Miyuki1234@','stream2','entrance',NULL,1,'2026-12-21 00:56:44','2026-12-21 01:19:05');
/*!40000 ALTER TABLE `branch_cameras` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `branch_checkin_settings`
--

DROP TABLE IF EXISTS `branch_checkin_settings`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `branch_checkin_settings` (
  `branch_id` int NOT NULL,
  `qr_enabled` tinyint(1) NOT NULL DEFAULT '1',
  `face_kiosk_enabled` tinyint(1) NOT NULL DEFAULT '1',
  `cctv_enabled` tinyint(1) NOT NULL DEFAULT '0',
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`branch_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `branch_checkin_settings`
--

LOCK TABLES `branch_checkin_settings` WRITE;
/*!40000 ALTER TABLE `branch_checkin_settings` DISABLE KEYS */;
INSERT INTO `branch_checkin_settings` VALUES (1,1,1,1,'2026-12-21 00:56:44'),(2,1,1,0,'2026-12-21 01:05:22'),(3,1,1,0,NULL);
/*!40000 ALTER TABLE `branch_checkin_settings` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `branch_closures`
--

DROP TABLE IF EXISTS `branch_closures`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `branch_closures` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int DEFAULT NULL COMMENT 'NULL = semua cabang',
  `start_date` date NOT NULL,
  `end_date` date NOT NULL,
  `reason` varchar(150) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_branch_closures_range` (`start_date`,`end_date`),
  KEY `idx_branch_closures_branch` (`branch_id`),
  KEY `branch_closures_user_fk` (`created_by`),
  CONSTRAINT `branch_closures_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE CASCADE,
  CONSTRAINT `branch_closures_user_fk` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=903 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `branch_closures`
--

LOCK TABLES `branch_closures` WRITE;
/*!40000 ALTER TABLE `branch_closures` DISABLE KEYS */;
/*!40000 ALTER TABLE `branch_closures` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `branch_product_stock`
--

DROP TABLE IF EXISTS `branch_product_stock`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `branch_product_stock` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL,
  `product_id` int NOT NULL,
  `stock` int NOT NULL DEFAULT '0',
  `min_stock` int DEFAULT '5',
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_branch_product` (`branch_id`,`product_id`),
  KEY `idx_product_stock` (`product_id`),
  CONSTRAINT `branch_product_stock_ibfk_1` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE CASCADE,
  CONSTRAINT `branch_product_stock_ibfk_2` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=61 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `branch_product_stock`
--

LOCK TABLES `branch_product_stock` WRITE;
/*!40000 ALTER TABLE `branch_product_stock` DISABLE KEYS */;
INSERT INTO `branch_product_stock` VALUES (1,1,1,13,5,'2026-02-17 09:25:50'),(2,1,2,98,5,'2026-12-21 13:46:57'),(3,1,3,50,10,NULL),(4,1,4,45,10,'2026-12-19 15:40:33'),(5,1,5,14,5,'2026-02-09 03:49:22'),(6,1,6,13,3,'2026-02-08 23:22:00'),(7,1,7,5,3,'2026-02-09 03:49:22'),(8,1,8,998,0,'2026-01-30 04:23:56'),(9,1,9,999,0,'2026-01-31 15:44:25'),(10,2,1,8,3,NULL),(11,2,2,8,3,'2026-12-20 21:41:06'),(12,2,3,25,5,NULL),(13,2,4,25,5,NULL),(14,2,5,10,3,NULL),(15,2,6,8,2,NULL),(16,2,7,8,2,NULL),(17,2,8,999,0,NULL),(18,2,9,999,0,NULL),(19,3,1,7,3,NULL),(20,3,2,5,3,NULL),(21,3,3,23,5,NULL),(22,3,4,23,5,NULL),(23,3,5,6,3,NULL),(24,3,6,7,2,NULL),(25,3,7,5,2,NULL),(26,3,8,999,0,NULL),(27,3,9,999,0,NULL),(28,1,10,20,5,NULL),(29,2,10,20,5,NULL),(30,3,10,20,5,NULL),(31,1,11,29,5,'2026-12-21 13:46:57'),(32,2,11,15,3,NULL),(33,3,11,12,3,NULL),(34,1,12,20,5,NULL),(35,2,12,10,3,NULL),(36,3,12,8,3,NULL),(37,1,13,58,5,'2026-12-21 13:46:57'),(38,2,13,30,3,NULL),(39,3,13,25,3,NULL),(40,1,14,37,5,'2026-12-21 13:46:57'),(41,2,14,20,3,NULL),(42,3,14,20,3,NULL),(43,1,15,50,5,NULL),(44,2,15,25,3,NULL),(45,3,15,20,3,NULL),(46,1,16,25,5,NULL),(47,2,16,12,3,NULL),(48,3,16,10,3,NULL),(49,1,17,40,5,NULL),(50,2,17,20,3,NULL),(51,3,17,15,3,NULL),(52,1,18,20,5,NULL),(53,2,18,10,3,NULL),(54,3,18,8,3,NULL),(55,1,19,15,5,NULL),(56,2,19,8,3,NULL),(57,3,19,6,3,NULL),(58,1,20,30,5,NULL),(59,2,20,15,3,NULL),(60,3,20,12,3,NULL);
/*!40000 ALTER TABLE `branch_product_stock` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `branches`
--

DROP TABLE IF EXISTS `branches`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `branches` (
  `id` int NOT NULL AUTO_INCREMENT,
  `code` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Kode unik cabang (JKT, TNG, BDG)',
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Nama cabang',
  `address` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `city` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `province` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `email` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `image` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `timezone` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT 'Asia/Jakarta',
  `opening_time` time DEFAULT '06:00:00',
  `closing_time` time DEFAULT '22:00:00',
  `capacity` int DEFAULT '50' COMMENT 'Kapasitas maksimal member di gym',
  `is_active` tinyint(1) DEFAULT '1',
  `sort_order` int DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `code` (`code`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `branches`
--

LOCK TABLES `branches` WRITE;
/*!40000 ALTER TABLE `branches` DISABLE KEYS */;
INSERT INTO `branches` VALUES (1,'JKT','Prime Fit Jakarta','Jl. Sudirman No. 100, Jakarta Pusat','Jakarta','DKI Jakarta','021-1234567','jakarta@moolaigym.com',NULL,'Asia/Jakarta','06:00:00','22:00:00',50,1,1,'2026-01-29 13:19:04','2026-12-20 13:13:46'),(2,'TNG','Prime Fit Tangerang','Jl. BSD Raya No. 50, Tangerang Selatan','Tangerang','Banten','021-7654321','tangerang@moolaigym.com',NULL,'Asia/Jakarta','06:00:00','22:00:00',50,1,2,'2026-01-29 13:19:04','2026-12-20 13:13:46'),(3,'BDG','Prime Fit Bandung','Jl. Dago No. 75, Bandung','Bandung','Jawa Barat','022-1234567','bandung@moolaigym.com',NULL,'Asia/Jakarta','06:00:00','21:00:00',50,1,3,'2026-01-29 13:19:04','2026-12-20 13:13:46');
/*!40000 ALTER TABLE `branches` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `checkin_qr_tokens`
--

DROP TABLE IF EXISTS `checkin_qr_tokens`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `checkin_qr_tokens` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `token` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `checkin_type` enum('gym','class_only','pt') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `booking_id` int DEFAULT NULL COMMENT 'FK ke class_bookings/pt_bookings tergantung checkin_type',
  `branch_id` int DEFAULT NULL,
  `is_checkout` tinyint(1) NOT NULL DEFAULT '0',
  `expires_at` datetime NOT NULL,
  `is_used` tinyint(1) NOT NULL DEFAULT '0',
  `used_at` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_token` (`token`),
  KEY `idx_user_expires` (`user_id`,`expires_at`),
  CONSTRAINT `checkin_qr_tokens_user_fk` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `checkin_qr_tokens`
--

LOCK TABLES `checkin_qr_tokens` WRITE;
/*!40000 ALTER TABLE `checkin_qr_tokens` DISABLE KEYS */;
INSERT INTO `checkin_qr_tokens` VALUES (1,22,'512e459ac5683d325c2e72db427cf940','pt',1,1,0,'2026-12-21 14:36:10',1,NULL,'2026-12-21 14:35:09'),(2,22,'b804f9e08d7906ffb8712a68d27a4731','pt',1,1,0,'2026-12-21 14:36:12',1,NULL,'2026-12-21 14:35:12'),(3,22,'b35ec1279e9dd00271e16418cbcb77dc','pt',1,1,0,'2026-12-21 14:46:27',0,NULL,'2026-12-21 14:45:26');
/*!40000 ALTER TABLE `checkin_qr_tokens` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `class_bookings`
--

DROP TABLE IF EXISTS `class_bookings`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `class_bookings` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL COMMENT 'Cabang tempat kelas',
  `user_id` int NOT NULL,
  `schedule_id` int NOT NULL,
  `class_date` date NOT NULL COMMENT 'Tanggal kelas yang di-booking',
  `access_type` enum('membership','class_pass') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Sumber akses: membership benefit atau class pass',
  `membership_id` int DEFAULT NULL COMMENT 'FK ke member_memberships jika pakai benefit membership',
  `class_pass_id` int DEFAULT NULL COMMENT 'FK ke member_class_passes jika pakai class pass',
  `status` enum('booked','attended','cancelled','no_show') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'booked',
  `booked_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `cancelled_at` datetime DEFAULT NULL,
  `cancellation_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `attended_at` datetime DEFAULT NULL,
  `arrived_at` datetime DEFAULT NULL,
  `completed_by` int DEFAULT NULL COMMENT 'User (trainer/staff) yang mark hadir',
  `waitlist_position` int DEFAULT NULL COMMENT 'Posisi di waitlist jika penuh',
  `notes` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_booking` (`user_id`,`schedule_id`,`class_date`),
  KEY `idx_class_booking_branch` (`branch_id`),
  KEY `idx_class_booking_date` (`class_date`),
  KEY `idx_class_booking_membership` (`membership_id`),
  KEY `idx_class_booking_class_pass` (`class_pass_id`),
  KEY `idx_booking_schedule_status` (`schedule_id`,`status`),
  KEY `idx_booking_session` (`schedule_id`,`class_date`,`status`),
  CONSTRAINT `class_bookings_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `class_bookings_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `class_bookings_ibfk_2` FOREIGN KEY (`schedule_id`) REFERENCES `class_schedules` (`id`),
  CONSTRAINT `class_bookings_ibfk_3` FOREIGN KEY (`membership_id`) REFERENCES `member_memberships` (`id`) ON DELETE SET NULL,
  CONSTRAINT `class_bookings_ibfk_4` FOREIGN KEY (`class_pass_id`) REFERENCES `member_class_passes` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `class_bookings`
--

LOCK TABLES `class_bookings` WRITE;
/*!40000 ALTER TABLE `class_bookings` DISABLE KEYS */;
/*!40000 ALTER TABLE `class_bookings` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `class_packages`
--

DROP TABLE IF EXISTS `class_packages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `class_packages` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `class_count` int NOT NULL COMMENT 'Jumlah kelas',
  `price` decimal(12,2) NOT NULL,
  `valid_days` int DEFAULT '30' COMMENT 'Masa berlaku dalam hari',
  `class_type_id` int DEFAULT NULL COMMENT 'NULL = semua jenis kelas',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `class_packages_ibfk_1` (`class_type_id`),
  CONSTRAINT `class_packages_ibfk_1` FOREIGN KEY (`class_type_id`) REFERENCES `class_types` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `class_packages`
--

LOCK TABLES `class_packages` WRITE;
/*!40000 ALTER TABLE `class_packages` DISABLE KEYS */;
INSERT INTO `class_packages` VALUES (1,'Single Class','Ikut 1 kelas',1,50000.00,7,NULL,1,'2026-01-29 13:19:05','2026-02-13 11:03:02'),(2,'5 Class Pass','Paket 5 kelas',5,200000.00,30,NULL,1,'2026-01-29 13:19:05',NULL),(3,'10 Class Pass','Paket 10 kelas',10,350000.00,60,NULL,1,'2026-01-29 13:19:05',NULL),(4,'Unlimited Monthly','Unlimited kelas 1 bulan',999,500000.00,30,NULL,1,'2026-01-29 13:19:05',NULL);
/*!40000 ALTER TABLE `class_packages` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `class_schedules`
--

DROP TABLE IF EXISTS `class_schedules`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `class_schedules` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL COMMENT 'Cabang tempat kelas diadakan',
  `class_type_id` int NOT NULL,
  `trainer_id` int DEFAULT NULL,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Override nama kelas',
  `day_of_week` tinyint(1) NOT NULL COMMENT '0=Sunday, 1=Monday, ..., 6=Saturday',
  `start_time` time NOT NULL,
  `end_time` time NOT NULL,
  `capacity` int NOT NULL DEFAULT '20',
  `room` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Studio A, Studio B, dll',
  `is_recurring` tinyint(1) DEFAULT '1' COMMENT 'Jadwal berulang tiap minggu',
  `specific_date` date DEFAULT NULL COMMENT 'Untuk kelas one-time',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_unique_schedule` (`branch_id`,`class_type_id`,`trainer_id`,`day_of_week`,`start_time`,`room`),
  KEY `idx_schedule_branch` (`branch_id`),
  KEY `idx_schedule_day` (`day_of_week`,`start_time`),
  KEY `class_schedules_ibfk_1` (`class_type_id`),
  KEY `class_schedules_ibfk_2` (`trainer_id`),
  CONSTRAINT `class_schedules_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `class_schedules_ibfk_1` FOREIGN KEY (`class_type_id`) REFERENCES `class_types` (`id`),
  CONSTRAINT `class_schedules_ibfk_2` FOREIGN KEY (`trainer_id`) REFERENCES `trainers` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=29 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `class_schedules`
--

LOCK TABLES `class_schedules` WRITE;
/*!40000 ALTER TABLE `class_schedules` DISABLE KEYS */;
INSERT INTO `class_schedules` VALUES (1,1,5,1,NULL,1,'06:30:00','07:00:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(2,1,5,1,NULL,3,'06:30:00','07:00:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(3,2,7,1,NULL,2,'19:00:00','19:55:00',25,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(4,2,5,1,NULL,6,'08:00:00','08:30:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(5,1,1,2,NULL,1,'07:00:00','08:00:00',20,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(6,1,4,2,NULL,3,'18:00:00','19:00:00',15,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(7,3,1,2,NULL,4,'07:00:00','08:00:00',20,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(8,3,4,2,NULL,6,'09:00:00','10:00:00',15,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(9,1,5,3,NULL,2,'06:30:00','07:00:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(10,1,5,3,NULL,4,'18:30:00','19:00:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(11,2,2,3,NULL,3,'18:00:00','18:45:00',15,'Cycling Room',1,NULL,1,'2026-12-20 22:08:29',NULL),(12,1,2,3,NULL,5,'18:00:00','18:45:00',15,'Cycling Room',1,NULL,1,'2026-12-20 22:08:29',NULL),(13,2,3,4,NULL,1,'19:00:00','20:00:00',25,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(14,3,3,4,NULL,3,'19:00:00','20:00:00',25,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(15,2,3,4,NULL,6,'10:00:00','11:00:00',25,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(16,3,3,4,NULL,5,'19:00:00','20:00:00',25,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(17,3,6,5,NULL,1,'18:00:00','19:00:00',15,'Boxing Area',1,NULL,1,'2026-12-20 22:08:29',NULL),(18,1,7,5,NULL,3,'19:00:00','19:55:00',25,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(19,3,6,5,NULL,5,'18:00:00','19:00:00',15,'Boxing Area',1,NULL,1,'2026-12-20 22:08:29',NULL),(20,1,6,5,NULL,6,'16:00:00','17:00:00',15,'Boxing Area',1,NULL,1,'2026-12-20 22:08:29',NULL),(21,1,4,6,NULL,2,'09:00:00','10:00:00',15,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(22,1,4,6,NULL,4,'09:00:00','10:00:00',15,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(23,1,1,6,NULL,5,'07:00:00','08:00:00',20,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(24,1,4,6,NULL,0,'08:00:00','09:00:00',15,'Studio A',1,NULL,1,'2026-12-20 22:08:29',NULL),(25,3,2,7,NULL,2,'18:00:00','18:45:00',15,'Cycling Room',1,NULL,1,'2026-12-20 22:08:29',NULL),(26,3,5,7,NULL,4,'06:30:00','07:00:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL),(27,2,2,7,NULL,6,'07:00:00','07:45:00',15,'Cycling Room',1,NULL,1,'2026-12-20 22:08:29',NULL),(28,2,5,7,NULL,0,'08:00:00','08:30:00',20,'Studio B',1,NULL,1,'2026-12-20 22:08:29',NULL);
/*!40000 ALTER TABLE `class_schedules` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `class_session_cancellations`
--

DROP TABLE IF EXISTS `class_session_cancellations`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `class_session_cancellations` (
  `id` int NOT NULL AUTO_INCREMENT,
  `schedule_id` int NOT NULL,
  `class_date` date NOT NULL,
  `reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `cancelled_by` int DEFAULT NULL COMMENT 'User CMS yang membatalkan sesi',
  `cancelled_bookings` int NOT NULL DEFAULT '0' COMMENT 'Jumlah booking yang dibatalkan + refund',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uniq_session_cancel` (`schedule_id`,`class_date`),
  KEY `idx_session_cancel_date` (`class_date`),
  KEY `class_session_cancellations_user_fk` (`cancelled_by`),
  CONSTRAINT `class_session_cancellations_schedule_fk` FOREIGN KEY (`schedule_id`) REFERENCES `class_schedules` (`id`),
  CONSTRAINT `class_session_cancellations_user_fk` FOREIGN KEY (`cancelled_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `class_session_cancellations`
--

LOCK TABLES `class_session_cancellations` WRITE;
/*!40000 ALTER TABLE `class_session_cancellations` DISABLE KEYS */;
/*!40000 ALTER TABLE `class_session_cancellations` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `class_types`
--

DROP TABLE IF EXISTS `class_types`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `class_types` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `default_duration` int DEFAULT '60' COMMENT 'Durasi default dalam menit',
  `default_capacity` int DEFAULT '20',
  `color` varchar(7) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT '#3B82F6' COMMENT 'Warna untuk calendar',
  `image` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `class_types`
--

LOCK TABLES `class_types` WRITE;
/*!40000 ALTER TABLE `class_types` DISABLE KEYS */;
INSERT INTO `class_types` VALUES (1,'Yoga','Yoga adalah kelas yang memadukan gerakan tubuh (asana), teknik pernapasan (pranayama), dan relaksasi untuk melatih kelenturan, keseimbangan, serta ketenangan pikiran. Setiap sesi dimulai dengan pemanasan ringan, dilanjutkan rangkaian pose berdiri, duduk, dan peregangan, lalu ditutup dengan relaksasi (savasana).\n\nKelas ini cocok untuk semua level, termasuk pemula. Instruktur akan memberikan variasi pose yang lebih mudah maupun lebih menantang sesuai kemampuan kamu.\n\nManfaat: meningkatkan fleksibilitas, memperbaiki postur, mengurangi stres, dan membantu tidur lebih nyenyak.\n\nYang perlu dibawa: pakaian yang nyaman dan menyerap keringat, handuk kecil, dan air minum. Matras tersedia di studio.',60,20,'#10B981',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12'),(2,'Spinning','Spinning adalah kelas bersepeda statis dalam ruangan dengan iringan musik yang energik. Instruktur akan memandu kamu melalui berbagai simulasi rute, mulai dari jalan datar, tanjakan, hingga sprint, dengan mengatur resistansi dan kecepatan pedal.\n\nIntensitas bisa kamu sesuaikan sendiri lewat tuas resistansi, sehingga kelas ini tetap nyaman untuk pemula namun menantang bagi yang sudah terbiasa.\n\nManfaat: membakar banyak kalori, meningkatkan daya tahan jantung dan paru-paru, serta menguatkan otot kaki dan bokong dengan dampak rendah pada lutut.\n\nYang perlu dibawa: sepatu olahraga bersol keras, handuk, dan botol air minum. Datang 10 menit lebih awal untuk mengatur tinggi sadel.',45,15,'#EF4444',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12'),(3,'Zumba','Zumba adalah kelas dance fitness yang menggabungkan gerakan tari Latin seperti salsa, merengue, cumbia, dan reggaeton dengan latihan kardio. Suasananya seru seperti pesta, sehingga olahraga terasa menyenangkan tanpa terasa berat.\n\nTidak perlu pandai menari. Gerakan diajarkan secara bertahap dan diulang beberapa kali, jadi kamu bisa mengikuti sambil bersenang-senang.\n\nManfaat: membakar kalori, meningkatkan stamina dan koordinasi, serta membantu melepas stres.\n\nYang perlu dibawa: pakaian olahraga yang leluasa bergerak, sepatu yang nyaman untuk berputar, handuk, dan air minum.',60,25,'#F59E0B',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12'),(4,'Pilates','Pilates adalah latihan yang berfokus pada kekuatan otot inti (core), stabilitas, dan kontrol gerakan. Setiap gerakan dilakukan secara perlahan dan terkontrol dengan teknik pernapasan yang tepat, menggunakan matras maupun alat reformer.\n\nKelas ini cocok untuk pemula maupun yang sudah berpengalaman. Instruktur akan membantu memastikan posisi tubuh kamu benar agar latihan efektif dan aman.\n\nManfaat: menguatkan otot perut dan punggung, memperbaiki postur, meningkatkan kelenturan, dan membantu mencegah cedera.\n\nYang perlu dibawa: pakaian yang pas di badan, kaos kaki anti-slip (grip socks), handuk kecil, dan air minum.',60,15,'#8B5CF6',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12'),(5,'HIIT','HIIT (High Intensity Interval Training) adalah kelas latihan interval dengan intensitas tinggi. Kamu akan melakukan gerakan eksplosif seperti burpees, squat jump, mountain climber, dan battle rope dalam waktu singkat, diselingi jeda istirahat pendek.\n\nSesi berlangsung cepat namun efektif. Setiap gerakan disediakan versi yang lebih ringan, sehingga kamu bisa menyesuaikan intensitas dengan kondisi tubuh.\n\nManfaat: membakar lemak secara maksimal bahkan setelah latihan selesai (afterburn effect), meningkatkan kebugaran jantung, serta membangun kekuatan dan kecepatan.\n\nYang perlu dibawa: sepatu olahraga yang stabil, handuk, dan air minum yang cukup. Disarankan tidak makan berat 1-2 jam sebelum kelas.',30,20,'#EC4899',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12'),(6,'Boxing','Boxing adalah kelas latihan tinju untuk kebugaran. Kamu akan mempelajari teknik dasar seperti jab, cross, hook, dan uppercut, lalu mempraktikkannya dalam kombinasi pukulan menggunakan samsak dan pad, dipadukan dengan latihan kardio dan footwork.\n\nTidak ada sparring atau kontak fisik dengan peserta lain, sehingga kelas ini aman untuk pemula. Instruktur akan membimbing teknik yang benar agar terhindar dari cedera.\n\nManfaat: meningkatkan stamina, kekuatan lengan dan bahu, kecepatan reaksi, serta menjadi cara ampuh melepas stres.\n\nYang perlu dibawa: hand wrap (bisa dibeli di gym), sarung tinju jika punya, handuk, dan air minum.',60,15,'#1F2937',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12'),(7,'Body Combat','Body Combat adalah kelas kardio berenergi tinggi yang terinspirasi dari berbagai seni bela diri seperti karate, taekwondo, tinju, muay thai, dan kickboxing. Kamu akan melakukan kombinasi pukulan, tendangan, dan gerakan menghindar mengikuti irama musik.\n\nKelas ini tanpa kontak fisik dan tanpa alat, sehingga cocok untuk semua level. Gerakan diajarkan dari dasar dan bisa disesuaikan intensitasnya.\n\nManfaat: membakar kalori dalam jumlah besar, meningkatkan kekuatan, kelincahan, dan koordinasi tubuh, serta membangun rasa percaya diri.\n\nYang perlu dibawa: pakaian olahraga yang leluasa bergerak, sepatu olahraga, handuk, dan air minum.',55,25,'#DC2626',NULL,1,'2026-01-29 13:19:05','2026-12-20 12:50:12');
/*!40000 ALTER TABLE `class_types` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `class_waitlist`
--

DROP TABLE IF EXISTS `class_waitlist`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `class_waitlist` (
  `id` int NOT NULL AUTO_INCREMENT,
  `schedule_id` int NOT NULL,
  `class_date` date NOT NULL,
  `user_id` int NOT NULL,
  `branch_id` int DEFAULT NULL COMMENT 'Cabang jadwal kelas',
  `status` enum('waiting','promoted','left','skipped','expired') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'waiting',
  `booking_id` int DEFAULT NULL COMMENT 'Booking hasil promosi',
  `status_note` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Alasan skipped/expired',
  `promoted_at` datetime DEFAULT NULL,
  `left_at` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `waiting_key` tinyint GENERATED ALWAYS AS (if((`status` = _utf8mb4'waiting'),1,NULL)) STORED,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uniq_waitlist_waiting` (`schedule_id`,`class_date`,`user_id`,`waiting_key`),
  KEY `idx_waitlist_session` (`schedule_id`,`class_date`,`status`,`id`),
  KEY `idx_waitlist_user` (`user_id`,`status`),
  KEY `idx_waitlist_date` (`class_date`,`status`),
  KEY `idx_waitlist_branch` (`branch_id`),
  KEY `idx_waitlist_booking` (`booking_id`),
  CONSTRAINT `class_waitlist_booking_fk` FOREIGN KEY (`booking_id`) REFERENCES `class_bookings` (`id`) ON DELETE SET NULL,
  CONSTRAINT `class_waitlist_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL,
  CONSTRAINT `class_waitlist_schedule_fk` FOREIGN KEY (`schedule_id`) REFERENCES `class_schedules` (`id`),
  CONSTRAINT `class_waitlist_user_fk` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `class_waitlist`
--

LOCK TABLES `class_waitlist` WRITE;
/*!40000 ALTER TABLE `class_waitlist` DISABLE KEYS */;
/*!40000 ALTER TABLE `class_waitlist` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `discount_usages`
--

DROP TABLE IF EXISTS `discount_usages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `discount_usages` (
  `id` int NOT NULL AUTO_INCREMENT,
  `discount_type` enum('promo','voucher') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Jenis diskon',
  `discount_id` int NOT NULL COMMENT 'ID promo atau voucher',
  `user_id` int DEFAULT NULL,
  `transaction_id` int DEFAULT NULL,
  `discount_amount` decimal(12,2) NOT NULL,
  `used_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_discount_usage` (`discount_type`,`discount_id`,`user_id`),
  KEY `idx_discount_transaction` (`transaction_id`),
  KEY `discount_usages_user_fk` (`user_id`),
  CONSTRAINT `discount_usages_transaction_fk` FOREIGN KEY (`transaction_id`) REFERENCES `transactions` (`id`) ON DELETE SET NULL,
  CONSTRAINT `discount_usages_user_fk` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `discount_usages`
--

LOCK TABLES `discount_usages` WRITE;
/*!40000 ALTER TABLE `discount_usages` DISABLE KEYS */;
INSERT INTO `discount_usages` VALUES (2,'voucher',11,NULL,2,25000.00,'2026-12-21 13:46:58'),(3,'voucher',14,NULL,2,75000.00,'2026-12-21 13:46:58'),(4,'promo',20,22,1,150000.00,'2026-12-21 13:47:13');
/*!40000 ALTER TABLE `discount_usages` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `face_scan_logs`
--

DROP TABLE IF EXISTS `face_scan_logs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `face_scan_logs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int DEFAULT NULL,
  `source` enum('kiosk','cctv') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `camera_id` int DEFAULT NULL,
  `user_id` int DEFAULT NULL,
  `similarity` decimal(5,3) DEFAULT NULL,
  `status` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `action` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `message` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_face_scan_logs_branch` (`branch_id`,`created_at`),
  KEY `idx_face_scan_logs_user` (`user_id`,`created_at`)
) ENGINE=InnoDB AUTO_INCREMENT=262 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `face_scan_logs`
--

LOCK TABLES `face_scan_logs` WRITE;
/*!40000 ALTER TABLE `face_scan_logs` DISABLE KEYS */;
INSERT INTO `face_scan_logs` VALUES (1,1,'kiosk',NULL,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali. Daftarkan wajah atau gunakan QR.','2026-12-21 01:14:05'),(2,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:20:55'),(3,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:03'),(4,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:05'),(5,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:06'),(6,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:07'),(7,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:10'),(8,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:11'),(9,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:12'),(10,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:13'),(11,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:14'),(12,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:15'),(13,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:16'),(14,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:17'),(15,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:18'),(16,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:19'),(17,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:20'),(18,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:21'),(19,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:22'),(20,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:23'),(21,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:24'),(22,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:25'),(23,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:26'),(24,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:27'),(25,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:28'),(26,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:29'),(27,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:30'),(28,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:31'),(29,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:32'),(30,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:33'),(31,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:34'),(32,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:35'),(33,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:36'),(34,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:37'),(35,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:21:38'),(36,1,'kiosk',NULL,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali. Daftarkan wajah atau gunakan QR.','2026-12-21 01:21:40'),(37,1,'kiosk',NULL,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali. Daftarkan wajah atau gunakan QR.','2026-12-21 01:21:43'),(38,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:34'),(39,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:35'),(40,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:36'),(41,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:37'),(42,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:38'),(43,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:39'),(44,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:40'),(45,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:41'),(46,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:42'),(47,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:43'),(48,1,'kiosk',NULL,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali. Daftarkan wajah atau gunakan QR.','2026-12-21 01:35:46'),(49,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:50'),(50,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:51'),(51,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:52'),(52,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:53'),(53,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:54'),(54,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:55'),(55,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:56'),(56,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:57'),(57,1,'cctv',1,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:35:58'),(58,1,'kiosk',NULL,NULL,0.000,'unknown',NULL,'Wajah tidak dikenali. Daftarkan wajah atau gunakan QR.','2026-12-21 01:37:31'),(59,1,'cctv',1,22,0.553,'tracking',NULL,'Mengenali Yoga Nurrahman...','2026-12-21 01:42:41'),(60,1,'cctv',1,NULL,0.435,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:42:42'),(61,1,'cctv',1,NULL,0.349,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:42:43'),(62,1,'cctv',1,NULL,0.372,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:42:44'),(63,1,'cctv',1,22,0.660,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:42:45'),(64,1,'cctv',1,22,0.674,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:46'),(65,1,'cctv',1,22,0.688,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:47'),(66,1,'cctv',1,22,0.667,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:48'),(67,1,'cctv',1,22,0.654,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:49'),(68,1,'cctv',1,22,0.528,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:50'),(69,1,'cctv',1,22,0.488,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:51'),(70,1,'cctv',1,22,0.559,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:52'),(71,1,'cctv',1,22,0.543,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:53'),(72,1,'cctv',1,22,0.567,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:54'),(73,1,'cctv',1,22,0.524,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:55'),(74,1,'cctv',1,22,0.511,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:56'),(75,1,'cctv',1,22,0.566,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:57'),(76,1,'cctv',1,NULL,0.394,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:42:58'),(77,1,'cctv',1,22,0.499,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:59'),(78,1,'cctv',1,22,0.592,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:42:59'),(79,1,'cctv',1,22,0.637,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:01'),(80,1,'cctv',1,22,0.628,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:02'),(81,1,'cctv',1,NULL,0.359,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:03'),(82,1,'cctv',1,22,0.667,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:03'),(83,1,'cctv',1,22,0.677,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:05'),(84,1,'cctv',1,22,0.698,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:06'),(85,1,'cctv',1,22,0.713,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:07'),(86,1,'cctv',1,22,0.677,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:08'),(87,1,'cctv',1,22,0.723,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:09'),(88,1,'cctv',1,22,0.740,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:10'),(89,1,'cctv',1,22,0.691,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:11'),(90,1,'cctv',1,22,0.465,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:12'),(91,1,'cctv',1,22,0.555,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:16'),(92,1,'cctv',1,22,0.609,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:17'),(93,1,'cctv',1,22,0.604,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:19'),(94,1,'cctv',1,22,0.653,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:19'),(95,1,'cctv',1,NULL,0.416,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:21'),(96,1,'cctv',1,NULL,0.354,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:21'),(97,1,'cctv',1,22,0.480,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:23'),(98,1,'cctv',1,22,0.677,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:23'),(99,1,'cctv',1,22,0.505,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:24'),(100,1,'cctv',1,NULL,0.384,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:25'),(101,1,'cctv',1,22,0.573,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:27'),(102,1,'cctv',1,22,0.604,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:27'),(103,1,'cctv',1,22,0.538,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:31'),(104,1,'cctv',1,NULL,0.408,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:32'),(105,1,'cctv',1,NULL,0.370,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:33'),(106,1,'cctv',1,NULL,0.309,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:34'),(107,1,'cctv',1,NULL,0.286,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:43:35'),(108,1,'cctv',1,22,0.634,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:36'),(109,1,'cctv',1,22,0.514,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:37'),(110,1,'cctv',1,22,0.596,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:38'),(111,1,'cctv',1,22,0.585,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:39'),(112,1,'cctv',1,22,0.585,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:40'),(113,1,'cctv',1,22,0.689,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:41'),(114,1,'cctv',1,22,0.565,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:42'),(115,1,'cctv',1,22,0.585,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:43'),(116,1,'cctv',1,22,0.635,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:44'),(117,1,'cctv',1,22,0.567,'tracking',NULL,'Mengenali Yoga Nurrahman...','2026-12-21 01:43:45'),(118,1,'cctv',1,22,0.535,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:43:46'),(119,1,'cctv',1,22,0.640,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:47'),(120,1,'cctv',1,22,0.517,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:48'),(121,1,'cctv',1,22,0.680,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:49'),(122,1,'cctv',1,22,0.652,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:50'),(123,1,'cctv',1,22,0.647,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:51'),(124,1,'cctv',1,22,0.583,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:52'),(125,1,'cctv',1,22,0.603,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:53'),(126,1,'cctv',1,22,0.662,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:54'),(127,1,'cctv',1,22,0.614,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:55'),(128,1,'cctv',1,22,0.607,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:56'),(129,1,'cctv',1,22,0.538,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:57'),(130,1,'cctv',1,22,0.603,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:58'),(131,1,'cctv',1,22,0.580,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:43:59'),(132,1,'cctv',1,22,0.565,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:00'),(133,1,'cctv',1,22,0.534,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:01'),(134,1,'cctv',1,22,0.561,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:02'),(135,1,'cctv',1,22,0.600,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:03'),(136,1,'cctv',1,22,0.461,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:04'),(137,1,'cctv',1,NULL,0.270,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:44:05'),(138,1,'cctv',1,22,0.712,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:06'),(139,1,'cctv',1,22,0.721,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:07'),(140,1,'cctv',1,22,0.752,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:08'),(141,1,'cctv',1,22,0.741,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:09'),(142,1,'cctv',1,22,0.718,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:10'),(143,1,'cctv',1,22,0.735,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:11'),(144,1,'cctv',1,22,0.660,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:12'),(145,1,'cctv',1,22,0.676,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:13'),(146,1,'cctv',1,22,0.689,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:14'),(147,1,'cctv',1,NULL,0.294,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:44:15'),(148,1,'cctv',1,22,0.597,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:16'),(149,1,'cctv',1,22,0.613,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:17'),(150,1,'cctv',1,22,0.605,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:18'),(151,1,'cctv',1,22,0.553,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:19'),(152,1,'cctv',1,22,0.596,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:20'),(153,1,'cctv',1,22,0.620,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:21'),(154,1,'cctv',1,22,0.649,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:22'),(155,1,'cctv',1,22,0.601,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:23'),(156,1,'cctv',1,22,0.614,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:24'),(157,1,'cctv',1,22,0.608,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:25'),(158,1,'cctv',1,22,0.607,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:26'),(159,1,'cctv',1,22,0.614,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:27'),(160,1,'cctv',1,22,0.606,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:28'),(161,1,'cctv',1,22,0.624,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:29'),(162,1,'cctv',1,22,0.618,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:30'),(163,1,'cctv',1,22,0.622,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:31'),(164,1,'cctv',1,22,0.586,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:32'),(165,1,'cctv',1,22,0.616,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:33'),(166,1,'cctv',1,22,0.729,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:34'),(167,1,'cctv',1,22,0.697,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:35'),(168,1,'cctv',1,22,0.701,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:36'),(169,1,'cctv',1,NULL,0.426,'unknown',NULL,'Wajah tidak dikenali','2026-12-21 01:44:37'),(170,1,'cctv',1,22,0.641,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:38'),(171,1,'cctv',1,22,0.663,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:39'),(172,1,'cctv',1,22,0.671,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:40'),(173,1,'cctv',1,22,0.625,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:41'),(174,1,'cctv',1,22,0.587,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:42'),(175,1,'cctv',1,22,0.662,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:43'),(176,1,'cctv',1,22,0.644,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:44'),(177,1,'cctv',1,22,0.675,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:45'),(178,1,'cctv',1,22,0.662,'tracking',NULL,'Mengenali Yoga Nurrahman...','2026-12-21 01:44:46'),(179,1,'cctv',1,22,0.667,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:44:47'),(180,1,'cctv',1,22,0.628,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:48'),(181,1,'cctv',1,22,0.553,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:49'),(182,1,'cctv',1,22,0.573,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:50'),(183,1,'cctv',1,22,0.724,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:51'),(184,1,'cctv',1,22,0.659,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:52'),(185,1,'cctv',1,22,0.567,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:54'),(186,1,'cctv',1,22,0.608,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:54'),(187,1,'cctv',1,22,0.671,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:55'),(188,1,'cctv',1,22,0.711,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:56'),(189,1,'cctv',1,22,0.643,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:57'),(190,1,'cctv',1,22,0.669,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:58'),(191,1,'cctv',1,22,0.671,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:44:59'),(192,1,'cctv',1,22,0.633,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:00'),(193,1,'cctv',1,22,0.614,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:01'),(194,1,'cctv',1,22,0.638,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:02'),(195,1,'cctv',1,22,0.631,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:03'),(196,1,'cctv',1,22,0.659,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:04'),(197,1,'cctv',1,22,0.636,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:05'),(198,1,'cctv',1,22,0.621,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:06'),(199,1,'cctv',1,22,0.655,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:07'),(200,1,'cctv',1,22,0.650,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:08'),(201,1,'cctv',1,22,0.664,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:09'),(202,1,'cctv',1,22,0.646,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:10'),(203,1,'cctv',1,22,0.640,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:11'),(204,1,'cctv',1,22,0.616,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:12'),(205,1,'cctv',1,22,0.645,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:14'),(206,1,'cctv',1,22,0.710,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:15'),(207,1,'cctv',1,22,0.633,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:15'),(208,1,'cctv',1,22,0.641,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:17'),(209,1,'cctv',1,22,0.697,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:17'),(210,1,'cctv',1,22,0.656,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:19'),(211,1,'cctv',1,22,0.633,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:19'),(212,1,'cctv',1,22,0.650,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:20'),(213,1,'cctv',1,22,0.647,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:21'),(214,1,'cctv',1,22,0.661,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:23'),(215,1,'cctv',1,22,0.651,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:23'),(216,1,'cctv',1,22,0.640,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:24'),(217,1,'cctv',1,22,0.683,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:25'),(218,1,'cctv',1,22,0.658,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:26'),(219,1,'cctv',1,22,0.628,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:27'),(220,1,'cctv',1,22,0.633,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:28'),(221,1,'cctv',1,22,0.635,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:29'),(222,1,'cctv',1,22,0.647,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:31'),(223,1,'cctv',1,22,0.665,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:31'),(224,1,'cctv',1,22,0.630,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:33'),(225,1,'cctv',1,22,0.609,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:33'),(226,1,'cctv',1,22,0.614,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:34'),(227,1,'cctv',1,22,0.623,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:35'),(228,1,'cctv',1,22,0.526,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:37'),(229,1,'cctv',1,22,0.570,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:37'),(230,1,'cctv',1,22,0.543,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:39'),(231,1,'cctv',1,22,0.661,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:39'),(232,1,'cctv',1,22,0.656,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:41'),(233,1,'cctv',1,22,0.697,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:41'),(234,1,'cctv',1,22,0.636,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:43'),(235,1,'cctv',1,22,0.618,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:43'),(236,1,'cctv',1,22,0.707,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:44'),(237,1,'cctv',1,22,0.647,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:45'),(238,1,'cctv',1,22,0.605,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:46'),(239,1,'cctv',1,22,0.700,'tracking',NULL,'Mengenali Yoga Nurrahman...','2026-12-21 01:45:48'),(240,1,'cctv',1,22,0.754,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:45:48'),(241,1,'cctv',1,22,0.752,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:45:50'),(242,1,'kiosk',NULL,22,0.782,'challenge',NULL,'Tolehkan kepala ke kanan','2026-12-21 01:45:51'),(243,1,'kiosk',NULL,22,0.774,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:45:56'),(244,1,'kiosk',NULL,22,0.795,'challenge',NULL,'Tolehkan kepala ke kiri','2026-12-21 01:45:59'),(245,1,'kiosk',NULL,22,0.809,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:46:02'),(246,1,'kiosk',NULL,22,0.800,'challenge',NULL,'Tolehkan kepala ke kanan','2026-12-21 01:46:05'),(247,1,'kiosk',NULL,22,0.751,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:46:07'),(248,1,'kiosk',NULL,22,0.778,'challenge',NULL,'Tolehkan kepala ke kanan','2026-12-21 01:46:10'),(249,1,'kiosk',NULL,22,NULL,'rejected',NULL,'Waktu habis, ulangi','2026-12-21 01:46:25'),(250,1,'kiosk',NULL,22,0.772,'challenge',NULL,'Tolehkan kepala ke kanan','2026-12-21 01:46:29'),(251,1,'kiosk',NULL,22,0.731,'rejected',NULL,'Member tidak memiliki membership aktif','2026-12-21 01:46:34'),(252,1,'kiosk',NULL,22,0.804,'challenge',NULL,'Tolehkan kepala ke kiri','2026-12-21 01:46:37'),(253,1,'cctv',1,22,0.650,'tracking',NULL,'Mengenali Yoga Nurrahman...','2026-12-21 01:53:28'),(254,1,'cctv',1,22,0.662,'matched','gym_checkin','Selamat datang, Yoga Nurrahman! Check-in berhasil','2026-12-21 01:53:29'),(255,1,'cctv',1,22,0.631,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:53:30'),(256,1,'cctv',1,22,0.597,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:53:31'),(257,1,'cctv',1,22,0.675,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:53:32'),(258,1,'cctv',1,22,0.667,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:53:33'),(259,1,'cctv',1,22,0.780,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:53:34'),(260,1,'cctv',1,22,0.650,'cooldown',NULL,'Yoga Nurrahman sudah diproses','2026-12-21 01:53:35'),(261,1,'kiosk',NULL,22,0.490,'challenge',NULL,'Tolehkan kepala ke kanan','2026-12-21 18:07:56');
/*!40000 ALTER TABLE `face_scan_logs` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `fin_accounts`
--

DROP TABLE IF EXISTS `fin_accounts`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `fin_accounts` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `type` enum('cash','bank','ewallet','payable') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'cash',
  `branch_id` int DEFAULT NULL,
  `account_number` varchar(60) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `account_holder` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `opening_balance` decimal(14,2) NOT NULL DEFAULT '0.00',
  `opening_date` date DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `sort_order` int NOT NULL DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_fin_accounts_branch` (`branch_id`),
  CONSTRAINT `fin_accounts_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `fin_accounts`
--

LOCK TABLES `fin_accounts` WRITE;
/*!40000 ALTER TABLE `fin_accounts` DISABLE KEYS */;
INSERT INTO `fin_accounts` VALUES (1,'Kas Pusat','cash',NULL,NULL,NULL,0.00,NULL,1,1,'2026-12-22 04:16:27','2026-12-22 07:00:31'),(2,'BCA','bank',NULL,NULL,NULL,0.00,NULL,1,2,'2026-12-22 04:16:27','2026-12-22 05:08:10'),(3,'Utang Usaha','payable',NULL,NULL,NULL,0.00,NULL,1,9,'2026-12-22 05:24:07',NULL),(4,'Midtrans','ewallet',NULL,NULL,NULL,0.00,NULL,1,3,'2026-12-22 05:45:42',NULL),(5,'Kas Kasir JKT','cash',1,NULL,NULL,0.00,NULL,1,1,'2026-12-22 06:59:03',NULL),(6,'Kas Kasir TNG','cash',2,NULL,NULL,0.00,NULL,1,1,'2026-12-22 06:59:03',NULL),(7,'Kas Kasir BDG','cash',3,NULL,NULL,0.00,NULL,1,1,'2026-12-22 06:59:03',NULL);
/*!40000 ALTER TABLE `fin_accounts` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `fin_categories`
--

DROP TABLE IF EXISTS `fin_categories`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `fin_categories` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `kind` enum('income','expense','equity','liability','asset') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `cash_flow_group` enum('operating','investing','financing') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'operating',
  `system_key` varchar(40) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `sort_order` int NOT NULL DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fin_categories_name` (`name`),
  UNIQUE KEY `uq_fin_categories_system` (`system_key`)
) ENGINE=InnoDB AUTO_INCREMENT=91 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `fin_categories`
--

LOCK TABLES `fin_categories` WRITE;
/*!40000 ALTER TABLE `fin_categories` DISABLE KEYS */;
INSERT INTO `fin_categories` VALUES (1,'Penjualan Membership','income','operating','revenue_membership',1,1,'2026-12-22 04:16:27'),(2,'Penjualan Kelas','income','operating','revenue_class_pass',1,2,'2026-12-22 04:16:27'),(3,'Penjualan PT','income','operating','revenue_pt_package',1,3,'2026-12-22 04:16:27'),(4,'Penjualan Produk','income','operating','revenue_product',1,4,'2026-12-22 04:16:27'),(5,'Sewa Barang','income','operating','revenue_rental',1,5,'2026-12-22 04:16:27'),(6,'Penjualan Layanan','income','operating','revenue_service',1,6,'2026-12-22 04:16:27'),(7,'Service Charge','income','operating','income_service_charge',1,7,'2026-12-22 04:16:27'),(8,'Poin Hangus','income','operating','income_points_expired',1,8,'2026-12-22 04:16:27'),(9,'Pendapatan Lain-lain','income','operating','other_income',1,9,'2026-12-22 04:16:27'),(10,'Harga Pokok Penjualan','expense','operating','cogs',1,20,'2026-12-22 04:16:27'),(11,'Beban Program Poin','expense','operating','points_expense',1,21,'2026-12-22 04:16:27'),(12,'Pembelian Stok','expense','operating','stock_purchase',1,22,'2026-12-22 04:16:27'),(13,'Selisih / Rusak Stok','expense','operating','stock_loss',1,23,'2026-12-22 04:16:27'),(14,'Selisih Kas','expense','operating','cash_difference',1,24,'2026-12-22 04:16:27'),(15,'Gaji & Upah','expense','operating','expense_salary',1,30,'2026-12-22 04:16:27'),(16,'Sewa Tempat','expense','operating','expense_rent',1,31,'2026-12-22 04:16:27'),(17,'Listrik, Air & Internet','expense','operating','expense_utilities',1,32,'2026-12-22 04:16:27'),(18,'Perawatan Alat & Gedung','expense','operating','expense_maintenance',1,33,'2026-12-22 04:16:27'),(19,'Marketing & Promosi','expense','operating','expense_marketing',1,34,'2026-12-22 04:16:27'),(20,'Perlengkapan & Kebersihan','expense','operating','expense_supplies',1,35,'2026-12-22 04:16:27'),(21,'Beban Lain-lain','expense','operating','other_expense',1,39,'2026-12-22 04:16:27'),(22,'Peralatan & Aset Tetap','asset','investing','fixed_assets',1,40,'2026-12-22 04:16:27'),(23,'Setoran Modal','equity','financing','capital_in',1,50,'2026-12-22 04:16:27'),(24,'Tarik Modal (Prive)','equity','financing','capital_out',1,51,'2026-12-22 04:16:27'),(25,'Saldo Awal','equity','financing','opening_equity',1,52,'2026-12-22 04:16:27'),(26,'Pajak Terutang','liability','operating','tax_payable',1,60,'2026-12-22 04:16:27'),(27,'Kewajiban Poin','liability','operating','points_liability',1,61,'2026-12-22 04:16:27'),(28,'Persediaan Barang','asset','operating','inventory',1,70,'2026-12-22 04:16:27'),(58,'Biaya Admin Bank','expense','operating','expense_bank_fee',1,36,'2026-12-22 05:32:55'),(59,'Komisi','expense','operating','expense_commission',1,30,'2026-12-22 05:52:04'),(90,'Antar Cabang','equity','financing','interbranch',1,53,'2026-12-22 06:38:41');
/*!40000 ALTER TABLE `fin_categories` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `fin_entries`
--

DROP TABLE IF EXISTS `fin_entries`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `fin_entries` (
  `id` int NOT NULL AUTO_INCREMENT,
  `entry_date` date NOT NULL,
  `branch_id` int DEFAULT NULL,
  `kind` enum('sale','refund','points','stock','purchase','income','expense','transfer','adjustment','capital','tax','opening','debt') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `source_type` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'manual',
  `source_id` int DEFAULT NULL,
  `account_id` int DEFAULT NULL,
  `category_id` int DEFAULT NULL,
  `amount` decimal(14,2) NOT NULL DEFAULT '0.00',
  `direction` enum('in','out','none') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'none',
  `description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `attachment` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  `voided_at` datetime DEFAULT NULL,
  `voided_by` int DEFAULT NULL,
  `void_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `pair_id` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fin_entries_source` (`source_type`,`source_id`),
  KEY `idx_fin_entries_date` (`entry_date`,`branch_id`),
  KEY `idx_fin_entries_account` (`account_id`,`entry_date`),
  KEY `fin_entries_actor_fk` (`created_by`),
  CONSTRAINT `fin_entries_actor_fk` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=313 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `fin_entries`
--

LOCK TABLES `fin_entries` WRITE;
/*!40000 ALTER TABLE `fin_entries` DISABLE KEYS */;
INSERT INTO `fin_entries` VALUES (252,'2026-12-21',1,'sale','transaction',1,5,NULL,3886000.00,'in','Penjualan SI-JKT-261221-0001',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(253,'2026-12-21',1,'sale','transaction',2,5,NULL,955840.00,'in','Penjualan SI-JKT-261221-0002',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(254,'2026-12-22',1,'points','point',1,NULL,NULL,512000.00,'none','Poin adjust ¬∑ Yoga Nurrahman',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(255,'2026-12-22',1,'opening','stock_opening',1001,NULL,NULL,3640000.00,'none','Saldo awal persediaan Whey Protein 1kg',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(256,'2026-12-22',2,'opening','stock_opening',1002,NULL,NULL,2240000.00,'none','Saldo awal persediaan Whey Protein 1kg',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(257,'2026-12-22',3,'opening','stock_opening',1003,NULL,NULL,1960000.00,'none','Saldo awal persediaan Whey Protein 1kg',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(258,'2026-12-21',1,'stock','stock_log',1,NULL,NULL,360000.00,'none','HPP BCAA 300g √ó2',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(259,'2026-12-21',1,'opening','stock_opening',2001,NULL,NULL,18000000.00,'none','Saldo awal persediaan BCAA 300g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(260,'2026-12-22',2,'opening','stock_opening',2002,NULL,NULL,1440000.00,'none','Saldo awal persediaan BCAA 300g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(261,'2026-12-22',3,'opening','stock_opening',2003,NULL,NULL,900000.00,'none','Saldo awal persediaan BCAA 300g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(262,'2026-12-22',1,'opening','stock_opening',3001,NULL,NULL,1000000.00,'none','Saldo awal persediaan Protein Shake',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(263,'2026-12-22',2,'opening','stock_opening',3002,NULL,NULL,500000.00,'none','Saldo awal persediaan Protein Shake',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(264,'2026-12-22',3,'opening','stock_opening',3003,NULL,NULL,460000.00,'none','Saldo awal persediaan Protein Shake',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(265,'2026-12-22',1,'opening','stock_opening',4001,NULL,NULL,180000.00,'none','Saldo awal persediaan Mineral Water 600ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(266,'2026-12-22',2,'opening','stock_opening',4002,NULL,NULL,100000.00,'none','Saldo awal persediaan Mineral Water 600ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(267,'2026-12-22',3,'opening','stock_opening',4003,NULL,NULL,92000.00,'none','Saldo awal persediaan Mineral Water 600ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(268,'2026-12-22',1,'opening','stock_opening',5001,NULL,NULL,210000.00,'none','Saldo awal persediaan Energy Bar',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(269,'2026-12-22',2,'opening','stock_opening',5002,NULL,NULL,150000.00,'none','Saldo awal persediaan Energy Bar',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(270,'2026-12-22',3,'opening','stock_opening',5003,NULL,NULL,90000.00,'none','Saldo awal persediaan Energy Bar',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(271,'2026-12-22',1,'opening','stock_opening',6001,NULL,NULL,1040000.00,'none','Saldo awal persediaan Gym T-Shirt',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(272,'2026-12-22',2,'opening','stock_opening',6002,NULL,NULL,640000.00,'none','Saldo awal persediaan Gym T-Shirt',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(273,'2026-12-22',3,'opening','stock_opening',6003,NULL,NULL,560000.00,'none','Saldo awal persediaan Gym T-Shirt',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(274,'2026-12-22',1,'opening','stock_opening',7001,NULL,NULL,300000.00,'none','Saldo awal persediaan Gym Gloves',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(275,'2026-12-22',2,'opening','stock_opening',7002,NULL,NULL,480000.00,'none','Saldo awal persediaan Gym Gloves',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(276,'2026-12-22',3,'opening','stock_opening',7003,NULL,NULL,300000.00,'none','Saldo awal persediaan Gym Gloves',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(277,'2026-12-22',1,'opening','stock_opening',10001,NULL,NULL,12000000.00,'none','Saldo awal persediaan Whey Protein Isolate Premium Rasa Cokelat Vanilla 2kg',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(278,'2026-12-22',2,'opening','stock_opening',10002,NULL,NULL,12000000.00,'none','Saldo awal persediaan Whey Protein Isolate Premium Rasa Cokelat Vanilla 2kg',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(279,'2026-12-22',3,'opening','stock_opening',10003,NULL,NULL,12000000.00,'none','Saldo awal persediaan Whey Protein Isolate Premium Rasa Cokelat Vanilla 2kg',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(280,'2026-12-21',1,'stock','stock_log',4,NULL,NULL,200000.00,'none','HPP Creatine Monohydrate 300g √ó1',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(281,'2026-12-21',1,'opening','stock_opening',11001,NULL,NULL,6000000.00,'none','Saldo awal persediaan Creatine Monohydrate 300g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(282,'2026-12-22',2,'opening','stock_opening',11002,NULL,NULL,3000000.00,'none','Saldo awal persediaan Creatine Monohydrate 300g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(283,'2026-12-22',3,'opening','stock_opening',11003,NULL,NULL,2400000.00,'none','Saldo awal persediaan Creatine Monohydrate 300g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(284,'2026-12-22',1,'opening','stock_opening',12001,NULL,NULL,4600000.00,'none','Saldo awal persediaan Pre-Workout 250g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(285,'2026-12-22',2,'opening','stock_opening',12002,NULL,NULL,2300000.00,'none','Saldo awal persediaan Pre-Workout 250g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(286,'2026-12-22',3,'opening','stock_opening',12003,NULL,NULL,1840000.00,'none','Saldo awal persediaan Pre-Workout 250g',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(287,'2026-12-21',1,'stock','stock_log',3,NULL,NULL,36000.00,'none','HPP Electrolyte Drink Mix (5 Sachet) √ó2',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(288,'2026-12-21',1,'opening','stock_opening',13001,NULL,NULL,1080000.00,'none','Saldo awal persediaan Electrolyte Drink Mix (5 Sachet)',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(289,'2026-12-22',2,'opening','stock_opening',13002,NULL,NULL,540000.00,'none','Saldo awal persediaan Electrolyte Drink Mix (5 Sachet)',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(290,'2026-12-22',3,'opening','stock_opening',13003,NULL,NULL,450000.00,'none','Saldo awal persediaan Electrolyte Drink Mix (5 Sachet)',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(291,'2026-12-21',1,'stock','stock_log',2,NULL,NULL,45000.00,'none','HPP Cold Brew Coffee 250ml √ó3',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(292,'2026-12-21',1,'opening','stock_opening',14001,NULL,NULL,600000.00,'none','Saldo awal persediaan Cold Brew Coffee 250ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(293,'2026-12-22',2,'opening','stock_opening',14002,NULL,NULL,300000.00,'none','Saldo awal persediaan Cold Brew Coffee 250ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(294,'2026-12-22',3,'opening','stock_opening',14003,NULL,NULL,300000.00,'none','Saldo awal persediaan Cold Brew Coffee 250ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(295,'2026-12-22',1,'opening','stock_opening',15001,NULL,NULL,900000.00,'none','Saldo awal persediaan Protein Cookies (isi 3)',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(296,'2026-12-22',2,'opening','stock_opening',15002,NULL,NULL,450000.00,'none','Saldo awal persediaan Protein Cookies (isi 3)',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(297,'2026-12-22',3,'opening','stock_opening',15003,NULL,NULL,360000.00,'none','Saldo awal persediaan Protein Cookies (isi 3)',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(298,'2026-12-22',1,'opening','stock_opening',16001,NULL,NULL,1750000.00,'none','Saldo awal persediaan Training Shorts',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(299,'2026-12-22',2,'opening','stock_opening',16002,NULL,NULL,840000.00,'none','Saldo awal persediaan Training Shorts',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(300,'2026-12-22',3,'opening','stock_opening',16003,NULL,NULL,700000.00,'none','Saldo awal persediaan Training Shorts',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(301,'2026-12-22',1,'opening','stock_opening',17001,NULL,NULL,1600000.00,'none','Saldo awal persediaan Shaker Bottle 700ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(302,'2026-12-22',2,'opening','stock_opening',17002,NULL,NULL,800000.00,'none','Saldo awal persediaan Shaker Bottle 700ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(303,'2026-12-22',3,'opening','stock_opening',17003,NULL,NULL,600000.00,'none','Saldo awal persediaan Shaker Bottle 700ml',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(304,'2026-12-22',1,'opening','stock_opening',18001,NULL,NULL,1800000.00,'none','Saldo awal persediaan Resistance Band Set',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(305,'2026-12-22',2,'opening','stock_opening',18002,NULL,NULL,900000.00,'none','Saldo awal persediaan Resistance Band Set',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(306,'2026-12-22',3,'opening','stock_opening',18003,NULL,NULL,720000.00,'none','Saldo awal persediaan Resistance Band Set',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(307,'2026-12-22',1,'opening','stock_opening',19001,NULL,NULL,2100000.00,'none','Saldo awal persediaan Yoga Mat 6mm',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(308,'2026-12-22',2,'opening','stock_opening',19002,NULL,NULL,1120000.00,'none','Saldo awal persediaan Yoga Mat 6mm',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(309,'2026-12-22',3,'opening','stock_opening',19003,NULL,NULL,840000.00,'none','Saldo awal persediaan Yoga Mat 6mm',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(310,'2026-12-22',1,'opening','stock_opening',20001,NULL,NULL,900000.00,'none','Saldo awal persediaan Jump Rope',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(311,'2026-12-22',2,'opening','stock_opening',20002,NULL,NULL,450000.00,'none','Saldo awal persediaan Jump Rope',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL),(312,'2026-12-22',3,'opening','stock_opening',20003,NULL,NULL,360000.00,'none','Saldo awal persediaan Jump Rope',NULL,NULL,NULL,NULL,NULL,'2026-12-22 06:59:04',NULL);
/*!40000 ALTER TABLE `fin_entries` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `fin_lines`
--

DROP TABLE IF EXISTS `fin_lines`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `fin_lines` (
  `id` int NOT NULL AUTO_INCREMENT,
  `entry_id` int NOT NULL,
  `account_id` int DEFAULT NULL,
  `category_id` int DEFAULT NULL,
  `debit` decimal(14,2) NOT NULL DEFAULT '0.00',
  `credit` decimal(14,2) NOT NULL DEFAULT '0.00',
  PRIMARY KEY (`id`),
  KEY `idx_fin_lines_entry` (`entry_id`),
  KEY `idx_fin_lines_account` (`account_id`),
  KEY `idx_fin_lines_category` (`category_id`),
  CONSTRAINT `fin_lines_entry_fk` FOREIGN KEY (`entry_id`) REFERENCES `fin_entries` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=649 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `fin_lines`
--

LOCK TABLES `fin_lines` WRITE;
/*!40000 ALTER TABLE `fin_lines` DISABLE KEYS */;
INSERT INTO `fin_lines` VALUES (523,252,5,NULL,3886000.00,0.00),(524,252,NULL,3,0.00,3350000.00),(525,252,NULL,26,0.00,368500.00),(526,252,NULL,7,0.00,167500.00),(527,253,5,NULL,955840.00,0.00),(528,253,NULL,4,0.00,824000.00),(529,253,NULL,26,0.00,90640.00),(530,253,NULL,7,0.00,41200.00),(531,254,NULL,11,512000.00,0.00),(532,254,NULL,27,0.00,512000.00),(533,255,NULL,28,3640000.00,0.00),(534,255,NULL,25,0.00,3640000.00),(535,256,NULL,28,2240000.00,0.00),(536,256,NULL,25,0.00,2240000.00),(537,257,NULL,28,1960000.00,0.00),(538,257,NULL,25,0.00,1960000.00),(539,258,NULL,10,360000.00,0.00),(540,258,NULL,28,0.00,360000.00),(541,259,NULL,28,18000000.00,0.00),(542,259,NULL,25,0.00,18000000.00),(543,260,NULL,28,1440000.00,0.00),(544,260,NULL,25,0.00,1440000.00),(545,261,NULL,28,900000.00,0.00),(546,261,NULL,25,0.00,900000.00),(547,262,NULL,28,1000000.00,0.00),(548,262,NULL,25,0.00,1000000.00),(549,263,NULL,28,500000.00,0.00),(550,263,NULL,25,0.00,500000.00),(551,264,NULL,28,460000.00,0.00),(552,264,NULL,25,0.00,460000.00),(553,265,NULL,28,180000.00,0.00),(554,265,NULL,25,0.00,180000.00),(555,266,NULL,28,100000.00,0.00),(556,266,NULL,25,0.00,100000.00),(557,267,NULL,28,92000.00,0.00),(558,267,NULL,25,0.00,92000.00),(559,268,NULL,28,210000.00,0.00),(560,268,NULL,25,0.00,210000.00),(561,269,NULL,28,150000.00,0.00),(562,269,NULL,25,0.00,150000.00),(563,270,NULL,28,90000.00,0.00),(564,270,NULL,25,0.00,90000.00),(565,271,NULL,28,1040000.00,0.00),(566,271,NULL,25,0.00,1040000.00),(567,272,NULL,28,640000.00,0.00),(568,272,NULL,25,0.00,640000.00),(569,273,NULL,28,560000.00,0.00),(570,273,NULL,25,0.00,560000.00),(571,274,NULL,28,300000.00,0.00),(572,274,NULL,25,0.00,300000.00),(573,275,NULL,28,480000.00,0.00),(574,275,NULL,25,0.00,480000.00),(575,276,NULL,28,300000.00,0.00),(576,276,NULL,25,0.00,300000.00),(577,277,NULL,28,12000000.00,0.00),(578,277,NULL,25,0.00,12000000.00),(579,278,NULL,28,12000000.00,0.00),(580,278,NULL,25,0.00,12000000.00),(581,279,NULL,28,12000000.00,0.00),(582,279,NULL,25,0.00,12000000.00),(583,280,NULL,10,200000.00,0.00),(584,280,NULL,28,0.00,200000.00),(585,281,NULL,28,6000000.00,0.00),(586,281,NULL,25,0.00,6000000.00),(587,282,NULL,28,3000000.00,0.00),(588,282,NULL,25,0.00,3000000.00),(589,283,NULL,28,2400000.00,0.00),(590,283,NULL,25,0.00,2400000.00),(591,284,NULL,28,4600000.00,0.00),(592,284,NULL,25,0.00,4600000.00),(593,285,NULL,28,2300000.00,0.00),(594,285,NULL,25,0.00,2300000.00),(595,286,NULL,28,1840000.00,0.00),(596,286,NULL,25,0.00,1840000.00),(597,287,NULL,10,36000.00,0.00),(598,287,NULL,28,0.00,36000.00),(599,288,NULL,28,1080000.00,0.00),(600,288,NULL,25,0.00,1080000.00),(601,289,NULL,28,540000.00,0.00),(602,289,NULL,25,0.00,540000.00),(603,290,NULL,28,450000.00,0.00),(604,290,NULL,25,0.00,450000.00),(605,291,NULL,10,45000.00,0.00),(606,291,NULL,28,0.00,45000.00),(607,292,NULL,28,600000.00,0.00),(608,292,NULL,25,0.00,600000.00),(609,293,NULL,28,300000.00,0.00),(610,293,NULL,25,0.00,300000.00),(611,294,NULL,28,300000.00,0.00),(612,294,NULL,25,0.00,300000.00),(613,295,NULL,28,900000.00,0.00),(614,295,NULL,25,0.00,900000.00),(615,296,NULL,28,450000.00,0.00),(616,296,NULL,25,0.00,450000.00),(617,297,NULL,28,360000.00,0.00),(618,297,NULL,25,0.00,360000.00),(619,298,NULL,28,1750000.00,0.00),(620,298,NULL,25,0.00,1750000.00),(621,299,NULL,28,840000.00,0.00),(622,299,NULL,25,0.00,840000.00),(623,300,NULL,28,700000.00,0.00),(624,300,NULL,25,0.00,700000.00),(625,301,NULL,28,1600000.00,0.00),(626,301,NULL,25,0.00,1600000.00),(627,302,NULL,28,800000.00,0.00),(628,302,NULL,25,0.00,800000.00),(629,303,NULL,28,600000.00,0.00),(630,303,NULL,25,0.00,600000.00),(631,304,NULL,28,1800000.00,0.00),(632,304,NULL,25,0.00,1800000.00),(633,305,NULL,28,900000.00,0.00),(634,305,NULL,25,0.00,900000.00),(635,306,NULL,28,720000.00,0.00),(636,306,NULL,25,0.00,720000.00),(637,307,NULL,28,2100000.00,0.00),(638,307,NULL,25,0.00,2100000.00),(639,308,NULL,28,1120000.00,0.00),(640,308,NULL,25,0.00,1120000.00),(641,309,NULL,28,840000.00,0.00),(642,309,NULL,25,0.00,840000.00),(643,310,NULL,28,900000.00,0.00),(644,310,NULL,25,0.00,900000.00),(645,311,NULL,28,450000.00,0.00),(646,311,NULL,25,0.00,450000.00),(647,312,NULL,28,360000.00,0.00),(648,312,NULL,25,0.00,360000.00);
/*!40000 ALTER TABLE `fin_lines` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `images`
--

DROP TABLE IF EXISTS `images`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `images` (
  `id` int NOT NULL AUTO_INCREMENT,
  `category` enum('splash_screen','onboarding','login','branch','banner','banner_member','banner_class','banner_pt','banner_product','pop_promo','product','class','pt','content','other') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Kategori penggunaan gambar',
  `reference_id` int DEFAULT NULL COMMENT 'FK ke record terkait (product_id, class_type_id, dll). NULL untuk gambar umum',
  `title` varchar(150) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Judul/alt text gambar',
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `file_path` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Path file gambar di storage',
  `file_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Nama file asli',
  `file_size` int DEFAULT NULL COMMENT 'Ukuran file dalam bytes',
  `mime_type` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'image/jpeg, image/png, image/webp',
  `width` int DEFAULT NULL COMMENT 'Lebar gambar dalam pixel',
  `height` int DEFAULT NULL COMMENT 'Tinggi gambar dalam pixel',
  `sort_order` int DEFAULT '0' COMMENT 'Urutan tampilan',
  `is_active` tinyint(1) DEFAULT '1',
  `start_date` datetime DEFAULT NULL COMMENT 'Tanggal mulai tampil (untuk banner/pop_promo)',
  `end_date` datetime DEFAULT NULL COMMENT 'Tanggal selesai tampil (untuk banner/pop_promo)',
  `deep_link` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'URL/deep link saat gambar diklik (untuk banner/pop_promo)',
  `platform` enum('all','mobile','web','cms') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT 'all' COMMENT 'Platform target tampil',
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_images_category` (`category`),
  KEY `idx_images_reference` (`category`,`reference_id`),
  KEY `idx_images_active` (`is_active`,`category`),
  KEY `idx_images_schedule` (`start_date`,`end_date`),
  KEY `idx_images_created_by` (`created_by`),
  CONSTRAINT `images_created_by_fk` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=89 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `images`
--

LOCK TABLES `images` WRITE;
/*!40000 ALTER TABLE `images` DISABLE KEYS */;
INSERT INTO `images` VALUES (1,'product',2,NULL,NULL,'uploads/images/product/7f5b85ed961c426a827e4e88d94f6acd.webp','scaled_BCAA 300g.webp',54122,'image/webp',800,800,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 15:58:51','2026-12-21 08:34:38'),(2,'product',6,NULL,NULL,'uploads/images/product/c8b46cb771fb41b1bbc79d6eb61318ab.webp','scaled_Gym T-Shirt.webp',42468,'image/webp',1200,1431,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 16:02:56','2026-12-21 08:34:38'),(3,'product',5,NULL,NULL,'uploads/images/product/bd766fd057e14da5b94aeff3e25b023d.webp','scaled_Energy Bar.webp',64718,'image/webp',736,736,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 16:03:22','2026-12-21 08:34:38'),(4,'class',1,NULL,NULL,'uploads/images/class/fdfe86955fa84f83b7f61be4664cac58.webp','scaled_yoga_1.webp',28386,'image/webp',880,587,1,0,NULL,NULL,NULL,'all',1,'2026-02-04 16:07:52','2026-12-21 08:34:38'),(5,'class',1,NULL,NULL,'uploads/images/class/03bd862f2d9442a88cc21947a4580817.webp','03bd862f2d9442a88cc21947a4580817.webp',33570,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 16:08:18','2026-12-21 08:34:38'),(12,'product',7,NULL,NULL,'uploads/images/product/6b695d754df24b2da5c517fb7cb59ea8.webp','scaled_Gym Gloves.webp',52216,'image/webp',1200,1200,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 16:50:48','2026-12-21 08:34:38'),(13,'product',4,NULL,NULL,'uploads/images/product/7ad339b4f5b54f4ca729ed955f6c3f38.webp','scaled_Mineral Water 600ml.webp',45854,'image/webp',736,736,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 16:51:31','2026-12-21 08:34:38'),(14,'splash_screen',NULL,'Splash Prime Fit',NULL,'uploads/images/splash_screen/5cd9669e2cfc4bf7afff30a99e51b5f4.webp','5cd9669e2cfc4bf7afff30a99e51b5f4.webp',34996,'image/webp',923,2000,0,1,NULL,NULL,NULL,'all',1,'2026-02-04 17:23:28','2026-12-21 08:34:38'),(15,'login',NULL,'Login Prime Fit',NULL,'uploads/images/login/cd5dea59b7e746cd93c7c2434c7a7cea.webp','cd5dea59b7e746cd93c7c2434c7a7cea.webp',99804,'image/webp',1600,1150,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 10:34:06','2026-12-21 08:34:38'),(17,'class',3,NULL,NULL,'uploads/images/class/27b9db624b4648ae822c6a8d57d441c7.webp','27b9db624b4648ae822c6a8d57d441c7.webp',62378,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 14:17:50','2026-12-21 08:34:38'),(19,'pt',2,NULL,NULL,'uploads/images/pt/d1299846e7074b6eb6e9dc1b29a3a422.webp','scaled_1000108390.webp',32516,'image/webp',736,981,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 15:16:36','2026-12-21 08:34:38'),(20,'pt',1,NULL,NULL,'uploads/images/pt/7cfab2a2d55041b186d8f24100913b31.webp','scaled_1000108414.webp',39004,'image/webp',736,981,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 15:52:16','2026-12-21 08:34:38'),(21,'content',NULL,'Makanan sehat untuk memenuhi kebutuhan olahraga','Banyak makanan yang dapat mempercepat massa otot dan menambah padat tulang','uploads/images/content/5ff0b01862b245139ebf671d95ffcf4e.webp','scaled_1000108417.webp',61096,'image/webp',736,552,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 16:05:52','2026-12-21 08:34:38'),(22,'content',NULL,'Jadwal tidur yang teratur','Penuhi kebutuhan tidur dan jangan sampai kekurangan pada kebutuhan tidur','uploads/images/content/fa2adf46522341e4acf6aa089bcc9284.webp','scaled_1000108418.webp',25674,'image/webp',728,765,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 16:08:07','2026-12-21 08:34:38'),(23,'content',NULL,'Libur lebaran sudah ditentukan','Libur ditetapkan pemerintah pada tanggal 18 - 24 Maret 2026','uploads/images/content/9f7e88903825450d8543b3b373ce70af.webp','scaled_1000108419.webp',61788,'image/webp',450,450,0,1,NULL,NULL,NULL,'all',1,'2026-02-06 16:15:04','2026-12-21 08:34:38'),(30,'product',7,NULL,NULL,'uploads/images/product/0aa8ea5f6fa9478c8af8754d018f74c1.webp','scaled_1000108875.webp',27334,'image/webp',736,736,1,1,NULL,NULL,NULL,'all',1,'2026-02-10 10:49:30','2026-12-21 08:34:38'),(31,'class',4,NULL,NULL,'uploads/images/class/cf701aceb94b41bdb45391b0a2a3b1f3.webp','cf701aceb94b41bdb45391b0a2a3b1f3.webp',28654,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-12 15:38:57','2026-12-21 08:34:38'),(32,'class',2,NULL,NULL,'uploads/images/class/e41b2ceb1a1442c58543d633301687f4.webp','e41b2ceb1a1442c58543d633301687f4.webp',63982,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-12 15:45:31','2026-12-21 08:34:38'),(33,'class',7,NULL,NULL,'uploads/images/class/9aebbf530dbb43c5a4377877d58e5e85.webp','9aebbf530dbb43c5a4377877d58e5e85.webp',45338,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-12 15:47:37','2026-12-21 08:34:38'),(34,'class',5,NULL,NULL,'uploads/images/class/f00fbc14e9d2401ab3467645f35e416b.webp','f00fbc14e9d2401ab3467645f35e416b.webp',62300,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-12 15:49:17','2026-12-21 08:34:38'),(35,'class',6,NULL,NULL,'uploads/images/class/890ae017f00b426d8fa69529073831a4.webp','890ae017f00b426d8fa69529073831a4.webp',37556,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-02-12 15:50:42','2026-12-21 08:34:38'),(36,'class',1,NULL,NULL,'uploads/images/class/c99da98f9fe54d3e9ce5d8ac68d184a7.webp','c99da98f9fe54d3e9ce5d8ac68d184a7.webp',36542,'image/webp',1200,675,1,1,NULL,NULL,NULL,'all',1,'2026-12-20 12:35:48','2026-12-21 08:34:38'),(37,'class',1,NULL,NULL,'uploads/images/class/92ac5c26dd10493d8c8b1c683f87721b.webp','92ac5c26dd10493d8c8b1c683f87721b.webp',49676,'image/webp',1200,675,2,1,NULL,NULL,NULL,'all',1,'2026-12-20 12:35:48','2026-12-21 08:34:38'),(38,'class',1,NULL,NULL,'uploads/images/class/f7d4117b5e174ad4b0bf131b1a46e449.webp','f7d4117b5e174ad4b0bf131b1a46e449.webp',159644,'image/webp',1200,675,3,1,NULL,NULL,NULL,'all',1,'2026-12-20 12:35:48','2026-12-21 08:34:38'),(39,'class',1,NULL,NULL,'uploads/images/class/02d158cd5780437f8506a2b8b4902bbb.webp','02d158cd5780437f8506a2b8b4902bbb.webp',29246,'image/webp',1200,675,4,1,NULL,NULL,NULL,'all',1,'2026-12-20 12:35:48','2026-12-21 08:34:38'),(40,'product',1,NULL,NULL,'uploads/images/product/0ede8a4a485041eeafda93adb474f2b1.webp','0ede8a4a485041eeafda93adb474f2b1.webp',31610,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(41,'product',3,NULL,NULL,'uploads/images/product/4676ba9e19484879a15371a7ef4cefef.webp','4676ba9e19484879a15371a7ef4cefef.webp',42086,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(42,'product',8,NULL,NULL,'uploads/images/product/ebea0642228d4fb49078ccd1e773a83c.webp','ebea0642228d4fb49078ccd1e773a83c.webp',90718,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(43,'product',9,NULL,NULL,'uploads/images/product/8689e2949d6b4d9ca09378cba4c2cb81.webp','8689e2949d6b4d9ca09378cba4c2cb81.webp',99554,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(44,'product',10,NULL,NULL,'uploads/images/product/be61d20318544b949bff663dd72a71b9.webp','be61d20318544b949bff663dd72a71b9.webp',40826,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(45,'product',11,NULL,NULL,'uploads/images/product/40285a0399e645a9bc5df251af834831.webp','40285a0399e645a9bc5df251af834831.webp',25142,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(46,'product',12,NULL,NULL,'uploads/images/product/2f458c3e6ba44ef39f27548265f72530.webp','2f458c3e6ba44ef39f27548265f72530.webp',41158,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(47,'product',13,NULL,NULL,'uploads/images/product/c34e6f927406464ebc1c4c84ec45b550.webp','c34e6f927406464ebc1c4c84ec45b550.webp',40634,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(48,'product',14,NULL,NULL,'uploads/images/product/8c7dd012d67648228edce5974f6c0721.webp','8c7dd012d67648228edce5974f6c0721.webp',31740,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(49,'product',15,NULL,NULL,'uploads/images/product/7a2e909d6150410eb932abc70ab51eb4.webp','7a2e909d6150410eb932abc70ab51eb4.webp',56786,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(50,'product',16,NULL,NULL,'uploads/images/product/ad4baf88e8934eaba8a8f957c3992247.webp','ad4baf88e8934eaba8a8f957c3992247.webp',13260,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(51,'product',17,NULL,NULL,'uploads/images/product/c25f03c1923d4233bd60cec3c6da3a7b.webp','c25f03c1923d4233bd60cec3c6da3a7b.webp',29560,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(52,'product',18,NULL,NULL,'uploads/images/product/ec460bc3fd7f41968145c7feca262416.webp','ec460bc3fd7f41968145c7feca262416.webp',154132,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(53,'product',19,NULL,NULL,'uploads/images/product/46b75bdce8124ffe9c07569ae46adde9.webp','46b75bdce8124ffe9c07569ae46adde9.webp',49452,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(54,'product',20,NULL,NULL,'uploads/images/product/7a7b0ebe5a224b178e30ddbba4bf18f0.webp','7a7b0ebe5a224b178e30ddbba4bf18f0.webp',19762,'image/webp',1000,1000,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:00:56','2026-12-21 08:34:38'),(55,'pt',3,NULL,NULL,'uploads/images/pt/8976010d4756453f836b69285edffc62.webp','8976010d4756453f836b69285edffc62.webp',24290,'image/webp',800,800,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(56,'pt',4,NULL,NULL,'uploads/images/pt/8157dbb8afa744018e646d6b6c184954.webp','8157dbb8afa744018e646d6b6c184954.webp',40680,'image/webp',800,800,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(57,'pt',5,NULL,NULL,'uploads/images/pt/a29386183cb249e291996194af2cf7c3.webp','a29386183cb249e291996194af2cf7c3.webp',73374,'image/webp',800,800,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(58,'pt',6,NULL,NULL,'uploads/images/pt/3a777b0dbfaa4dd5a800ff0480598827.webp','3a777b0dbfaa4dd5a800ff0480598827.webp',17030,'image/webp',800,800,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(59,'pt',7,NULL,NULL,'uploads/images/pt/53d81e86c7744428a2ba52514dac1903.webp','53d81e86c7744428a2ba52514dac1903.webp',21172,'image/webp',800,800,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(60,'content',NULL,'Jangan Lewatkan Pemanasan Sebelum Latihan','Pemanasan 5-10 menit membantu menaikkan suhu tubuh, melancarkan aliran darah ke otot, dan menyiapkan sendi sebelum latihan inti. Tubuh yang sudah hangat lebih lentur dan risiko cedera seperti otot tertarik jadi jauh lebih kecil.\n\nMulailah dengan gerakan ringan seperti jalan cepat, jumping jack, atau bersepeda santai. Lanjutkan dengan peregangan dinamis seperti arm circle, leg swing, dan lunges sambil berjalan. Hindari peregangan statis yang terlalu lama sebelum latihan berat; simpan untuk sesi pendinginan.\n\nTips: sesuaikan pemanasan dengan latihan yang akan dilakukan. Sebelum latihan kaki, perbanyak gerakan pinggul dan lutut; sebelum latihan dada, fokus pada bahu dan lengan.','uploads/images/content/8c2e18c1d9424c71ae19dc9ca98b6efa.webp','8c2e18c1d9424c71ae19dc9ca98b6efa.webp',86540,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(61,'content',NULL,'Cukupi Kebutuhan Cairan Saat Berolahraga','Saat berolahraga, tubuh kehilangan cairan melalui keringat. Kekurangan cairan walau hanya sedikit dapat menurunkan performa, membuat cepat lelah, pusing, hingga kram otot.\n\nMinumlah sekitar 400-600 ml air 1-2 jam sebelum latihan, lalu teguk 150-250 ml setiap 15-20 menit selama berolahraga. Setelah selesai, ganti cairan yang hilang secara bertahap. Untuk latihan lebih dari satu jam atau di ruangan yang panas, minuman elektrolit bisa membantu mengganti mineral yang ikut keluar bersama keringat.\n\nTips: perhatikan warna urine. Warna kuning pucat menandakan tubuh cukup cairan, sedangkan kuning pekat berarti kamu perlu minum lebih banyak.','uploads/images/content/849f84f7d7964b5380eb784a310482c5.webp','849f84f7d7964b5380eb784a310482c5.webp',35914,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(62,'content',NULL,'Panduan Latihan Beban untuk Pemula','Latihan beban bukan hanya untuk membentuk otot. Latihan ini juga membantu menguatkan tulang, meningkatkan metabolisme, dan memperbaiki postur tubuh.\n\nUntuk pemula, mulailah dengan beban ringan dan fokus pada teknik yang benar. Pilih gerakan dasar seperti squat, deadlift dengan dumbbell, dumbbell row, dan chest press. Lakukan 2-3 set dengan 10-12 repetisi per gerakan, 2-3 kali seminggu, dengan jeda istirahat minimal satu hari untuk otot yang sama.\n\nTips: naikkan beban secara bertahap ketika 12 repetisi sudah terasa mudah. Jangan ragu meminta bantuan personal trainer kami untuk memastikan gerakanmu aman dan efektif.','uploads/images/content/e5d4d37296e14ed99b7cadc0c1c6d3d1.webp','e5d4d37296e14ed99b7cadc0c1c6d3d1.webp',53164,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(63,'content',NULL,'Pentingnya Istirahat dan Pemulihan Otot','Otot justru tumbuh dan menjadi lebih kuat saat kamu beristirahat, bukan saat latihan. Tanpa pemulihan yang cukup, tubuh rentan mengalami kelelahan berlebih (overtraining), performa menurun, dan risiko cedera meningkat.\n\nBeri jeda 48 jam sebelum melatih kelompok otot yang sama dengan intensitas tinggi. Lakukan peregangan statis dan pendinginan setelah latihan, tidur 7-9 jam setiap malam, serta konsumsi protein yang cukup untuk membantu perbaikan otot. Di hari istirahat, aktivitas ringan seperti jalan santai atau yoga tetap bagus untuk melancarkan aliran darah.\n\nTips: nyeri otot ringan 1-2 hari setelah latihan itu normal. Namun jika nyeri terasa tajam atau tidak kunjung hilang, kurangi intensitas dan konsultasikan dengan trainer.','uploads/images/content/7cfc84bd6e314a809e41dbbe545bd4c1.webp','7cfc84bd6e314a809e41dbbe545bd4c1.webp',21816,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(64,'content',NULL,'5 Cara Agar Konsisten Berolahraga','Hasil olahraga datang dari konsistensi, bukan dari satu sesi yang sangat berat. Berikut beberapa cara agar olahraga menjadi kebiasaan:\n\n1. Tentukan jadwal tetap, misalnya Senin, Rabu, dan Jumat pagi, lalu perlakukan seperti janji penting.\n2. Mulai dari target kecil yang realistis, seperti 30 menit tiga kali seminggu.\n3. Pilih jenis latihan yang kamu nikmati. Coba berbagai kelas seperti yoga, zumba, atau boxing.\n4. Ajak teman atau gunakan personal trainer agar ada yang mengingatkan dan memotivasi.\n5. Catat progres, baik berat badan, beban angkatan, maupun jumlah kehadiran, supaya kemajuanmu terlihat.\n\nIngat, lebih baik latihan sebentar tapi rutin daripada lama tapi jarang.','uploads/images/content/ddc055f6eec842a494017d5c12280c8d.webp','ddc055f6eec842a494017d5c12280c8d.webp',70102,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',1,'2026-12-20 13:29:14','2026-12-21 08:34:38'),(65,'pop_promo',NULL,'Promo Akhir Tahun','Diskon 20% semua paket membership','uploads/images/pop_promo/ae3518b625934a1c9b1ae935da890f2f.webp','ae3518b625934a1c9b1ae935da890f2f.webp',86312,'image/webp',1080,1350,0,1,'2026-12-20 00:00:00','2027-01-05 23:59:59','shop:membership','all',1,'2026-12-20 22:18:24','2026-12-21 08:34:38'),(67,'banner_member',NULL,'Promo Akhir Tahun','Diskon 20% semua membership','uploads/images/banner_member/7d7503ebaecd4e43b84eb0b9733bb11d.webp','7d7503ebaecd4e43b84eb0b9733bb11d.webp',56854,'image/webp',1440,560,0,1,'2026-12-20 00:00:00','2027-01-05 23:59:59','shop:membership','all',1,'2026-12-20 22:59:19','2026-12-21 08:34:38'),(68,'banner_member',NULL,'Mulai Perjalanan Fit-mu','Paket harian sampai tahunan','uploads/images/banner_member/dafdae39fdca4ce4858a471e89591028.webp','dafdae39fdca4ce4858a471e89591028.webp',41770,'image/webp',1440,560,1,1,NULL,NULL,'shop:membership','all',1,'2026-12-20 22:59:19','2026-12-21 08:34:38'),(69,'banner_class',NULL,'Kelas Grup','Yoga, Zumba, HIIT, Boxing & lainnya','uploads/images/banner_class/3681c994cb414bbe9575ac84388341ab.webp','3681c994cb414bbe9575ac84388341ab.webp',50654,'image/webp',1440,560,0,1,NULL,NULL,'shop:class','all',1,'2026-12-20 22:59:19','2026-12-21 08:34:38'),(70,'banner_class',NULL,'Class Pass','Hemat ikut kelas favoritmu','uploads/images/banner_class/d7f5c994dc49459192cea44ca09c41ae.webp','d7f5c994dc49459192cea44ca09c41ae.webp',46682,'image/webp',1440,560,1,1,NULL,NULL,'shop:class','all',1,'2026-12-20 22:59:19','2026-12-21 08:34:38'),(71,'banner_pt',NULL,'Personal Trainer','Program khusus sesuai targetmu','uploads/images/banner_pt/6653760c5e77422e8ef11c304f2f7365.webp','6653760c5e77422e8ef11c304f2f7365.webp',43200,'image/webp',1440,560,0,1,NULL,NULL,'shop:pt','all',1,'2026-12-20 22:59:19','2026-12-21 08:34:38'),(72,'banner_pt',NULL,'7 Coach Bersertifikat','Pantau progres bareng coach','uploads/images/banner_pt/9842323e33814357b7b44f8a8a591ebf.webp','9842323e33814357b7b44f8a8a591ebf.webp',41954,'image/webp',1440,560,1,1,NULL,NULL,'shop:pt','all',1,'2026-12-20 22:59:19','2026-12-21 08:34:38'),(73,'banner_product',NULL,'Suplemen','Whey, creatine & pre-workout','uploads/images/banner_product/6f70a5e1a2b7455594cf11a93282845d.webp','6f70a5e1a2b7455594cf11a93282845d.webp',35198,'image/webp',1440,560,0,1,NULL,NULL,'shop:product','all',1,'2026-12-20 23:00:41','2026-12-21 08:34:38'),(74,'banner_product',NULL,'Perlengkapan Latihan','Yoga mat, resistance band & lainnya','uploads/images/banner_product/3608c84d6a444609bc2f5f2e9a8e2a12.webp','3608c84d6a444609bc2f5f2e9a8e2a12.webp',70384,'image/webp',1440,560,1,1,NULL,NULL,'shop:product','all',1,'2026-12-20 23:00:41','2026-12-21 08:34:38'),(75,'banner',NULL,'Promo Akhir Tahun','Diskon 20% semua membership','uploads/images/banner/eefbd16e45af481e905275eb947f5420.webp','eefbd16e45af481e905275eb947f5420.webp',80248,'image/webp',1440,576,0,1,'2026-12-20 00:00:00','2027-01-05 23:59:59','shop:membership','all',1,'2026-12-20 23:35:48','2026-12-21 08:34:38'),(76,'banner',NULL,'Kelas Grup','28 kelas seru setiap minggu','uploads/images/banner/fa7531f7f8c1454aa419e18b22618da7.webp','fa7531f7f8c1454aa419e18b22618da7.webp',44228,'image/webp',1440,576,1,1,NULL,NULL,'classes','all',1,'2026-12-20 23:35:48','2026-12-21 08:34:38'),(77,'banner',NULL,'Personal Trainer','Latihan terarah bareng coach','uploads/images/banner/dd49fe4073f748808cf2a7d47cb3de15.webp','dd49fe4073f748808cf2a7d47cb3de15.webp',37202,'image/webp',1440,576,2,1,NULL,NULL,'trainers','all',1,'2026-12-20 23:35:48','2026-12-21 08:34:38'),(78,'banner',NULL,'3 Cabang Prime Fit','Jakarta, Tangerang, Bandung','uploads/images/banner/80487a9c2a3e409ea463b723c3cba9f0.webp','80487a9c2a3e409ea463b723c3cba9f0.webp',45086,'image/webp',1440,576,3,1,NULL,NULL,NULL,'all',1,'2026-12-20 23:35:48','2026-12-21 08:34:38'),(82,'branch',1,NULL,NULL,'uploads/images/branch/edf93722fa3d4e7388313c318b1217f4.webp','unsplash-1540497077202-7c8a3999166f.webp',84178,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL),(83,'branch',1,NULL,NULL,'uploads/images/branch/c7add45a866d49d382e80814e8844bf1.webp','unsplash-1534438327276-14e5300c3a48.webp',75056,'image/webp',1200,675,1,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL),(84,'branch',1,NULL,NULL,'uploads/images/branch/abb8a8428edd4a01b62283be64eada80.webp','unsplash-1593079831268-3381b0db4a77.webp',78138,'image/webp',1200,675,2,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL),(85,'branch',2,NULL,NULL,'uploads/images/branch/c591d25c59ae45f6adc236e6bd9138d7.webp','unsplash-1571902943202-507ec2618e8f.webp',86134,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL),(86,'branch',2,NULL,NULL,'uploads/images/branch/26911da179bd486b84711f36f5c88470.webp','unsplash-1558611848-73f7eb4001a1.webp',66264,'image/webp',1200,675,1,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL),(87,'branch',3,NULL,NULL,'uploads/images/branch/b19ab5cbd1c343e2b7d398a462282337.webp','unsplash-1623874514711-0f321325f318.webp',121084,'image/webp',1200,675,0,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL),(88,'branch',3,NULL,NULL,'uploads/images/branch/14cea3e09c0f4a2eb8a8e9dbb635807c.webp','unsplash-1637666062717-1c6bcfa4a4df.webp',112736,'image/webp',1200,675,1,1,NULL,NULL,NULL,'all',NULL,'2026-12-21 15:57:32',NULL);
/*!40000 ALTER TABLE `images` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `member_checkins`
--

DROP TABLE IF EXISTS `member_checkins`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `member_checkins` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL COMMENT 'Cabang tempat check-in',
  `user_id` int NOT NULL,
  `checkin_type` enum('gym','class_only','pt') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'gym' COMMENT 'gym=akses penuh, class_only=hanya area kelas, pt=personal training',
  `membership_id` int DEFAULT NULL COMMENT 'Jika pakai membership',
  `visit_deducted` tinyint(1) DEFAULT NULL COMMENT '1=memotong kuota visit, 0=tidak, NULL=data lama',
  `class_pass_id` int DEFAULT NULL COMMENT 'Jika HANYA ikut kelas tanpa membership',
  `checkin_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `checkout_time` datetime DEFAULT NULL,
  `checkin_method` enum('qr_code','manual','card','face','auto') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'qr_code',
  `checked_in_by` int DEFAULT NULL COMMENT 'Staff yang check-in manual',
  `notes` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_checkin_branch` (`branch_id`),
  KEY `idx_checkin_user` (`user_id`),
  KEY `idx_checkin_date` (`checkin_time`),
  KEY `idx_checkin_type` (`checkin_type`),
  KEY `member_checkins_ibfk_2` (`membership_id`),
  KEY `member_checkins_ibfk_3` (`checked_in_by`),
  KEY `member_checkins_ibfk_4` (`class_pass_id`),
  CONSTRAINT `member_checkins_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `member_checkins_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `member_checkins_ibfk_2` FOREIGN KEY (`membership_id`) REFERENCES `member_memberships` (`id`) ON DELETE SET NULL,
  CONSTRAINT `member_checkins_ibfk_3` FOREIGN KEY (`checked_in_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `member_checkins_ibfk_4` FOREIGN KEY (`class_pass_id`) REFERENCES `member_class_passes` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `member_checkins`
--

LOCK TABLES `member_checkins` WRITE;
/*!40000 ALTER TABLE `member_checkins` DISABLE KEYS */;
/*!40000 ALTER TABLE `member_checkins` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `member_class_passes`
--

DROP TABLE IF EXISTS `member_class_passes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `member_class_passes` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `class_package_id` int NOT NULL,
  `transaction_id` int DEFAULT NULL,
  `total_classes` int NOT NULL,
  `used_classes` int DEFAULT '0',
  `remaining_classes` int GENERATED ALWAYS AS ((`total_classes` - `used_classes`)) STORED,
  `start_date` date NOT NULL,
  `expire_date` date NOT NULL,
  `status` enum('active','expired','completed') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'active',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_class_pass_user` (`user_id`),
  KEY `member_class_passes_ibfk_2` (`class_package_id`),
  CONSTRAINT `member_class_passes_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `member_class_passes_ibfk_2` FOREIGN KEY (`class_package_id`) REFERENCES `class_packages` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `member_class_passes`
--

LOCK TABLES `member_class_passes` WRITE;
/*!40000 ALTER TABLE `member_class_passes` DISABLE KEYS */;
/*!40000 ALTER TABLE `member_class_passes` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `member_faces`
--

DROP TABLE IF EXISTS `member_faces`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `member_faces` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `embedding` blob NOT NULL COMMENT 'float32 x 128 (L2-normalized) = 512 byte',
  `image_path` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Crop wajah (tidak dilayani publik)',
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_member_faces_user` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `member_faces`
--

LOCK TABLES `member_faces` WRITE;
/*!40000 ALTER TABLE `member_faces` DISABLE KEYS */;
INSERT INTO `member_faces` VALUES (1,22,_binary ';Ω\ÌΩ\Úf3>˝]=>7Å¥ºV\"f>\ry\Ù=\\Öì=∂ö\"º\ÌwáΩbñ›∫\Ÿwå<iòå=/j\œ=\◊U\⁄=D1µ=+ò°=)\◊.=f(æp\rtΩD\ÂœΩ\"éÃΩ¿§ >o0æ˙⁄≤<©©ªº\n¥\ =ÆÑΩ®íÿΩ\œÁóª\Ã\‡\’;pΩ\\=\‡\ÛyΩ\"0-æ\"”Ω\Ú:=\√k\’;\≈$F=uN\ıΩπ\ÜºS\≈æ%<©n\Ô<°˚\”=A:å<ôƒ∑Ω9œ∑º\r\¬\Ùº©©\Ú=tT∞=\Œ\˜/=¥ëÅ<L\\\‡=wK≥<T\ZÇΩüæbÃëΩ£º∂ÉSæ∑†¿º3∑;,Sñ=Ü†ºˇ=˛M<ë\‹;’ãJ<\0∂>>M(æΩ9;&æ6>ô\„=¶|>†hù:\√+i=¢\r\0>\"nã∫è&æpÿù<ô4\Ê;Fæ∞Ωa>\ÎH•º{ôª=\'4;óF<\√‹¶Ω\kEº\„˙~=bÃÖΩ^´\€=Ö∑)Ω\rº∏à= 8Lº¡b$<∫Æ™ΩäPuºïj\ı=Ç\»=Å\ \\=\«\√æå∑ÜΩ*[\ƒ=UΩ[´7æ†æ;Ω◊óΩ>NøΩ\\	ÍΩúÍ§Ω.\“A<º∆ç<\»\ÃdΩt/ó<á^‹ºíb\ﬂ<5m;É˝æ\3wº\«v7æ•\'H:å/ÉΩi/…Ω\\ì=27ΩCñ⁄Ω\Áy\\Ω','data/faces/22/adec52044e634f6fa19f4191b5f614e8.jpg',22,'2026-12-21 01:42:07'),(2,22,_binary '\‚ææ™)#>\«[\Z>∞M«Ω>ªc>\‰\…=`$=\œæÃÆ Ω\Ï\œL=8Ω!P-=Ç_B=≥–Ü=\€jπ=3•ö=ﬁçª<∞≠Læï¡7Ωã\ﬁ\Ω∑iDΩJò´=¸ïYæ=–Ω¸Ñ;\ëO=MäΩe∞˘<\‹\Ú Ωà®¢Ω˙é;Åï=\⁄BlΩûÖæ\„Z=äaΩr\Ë\⁄<vΩä$\˜ºÇsΩq∞æ\“3~=¢(æ∂>[ò\≈=ïáeΩ¶jn=ﬁôÑ=‹µ;<Oè\Â<¥8,=]î.Ω˙Y\—=R\ËT=$\‡∫ô∆ºx\À=S‡ΩûÑeΩ9Ω˛Ω}K∂=~T=â¨\Ê;éï\√=L\“=∞b=\Ù\Ã>\◊\Õ\˜;\nå¥Ωë[¢ΩªJ>∫0P=I]=yg›Ω\‘q\·;ãg¿=\ƒ\’DΩ\Ù\ÿ\'ΩãπMΩ(Ω\›CΩ\'>∂¯=?õW=\⁄Qé7@Yi=\Ãuö=z\Ω\ˆ®<\—ˇæ.µ=s\–<B˝Ω\Á[Ωø#úº\˜rq=é“ΩYå\Û=\„è=H°=\ÿΩ=\rÔëΩà¥WΩ$Y;\ëΩ˘∆ãæ\Û~ŸΩ™ÊÑº\ˆΩDΩülFª˘\√WΩ\'çÉ=\÷TJΩ]ÀπºﬂΩ?Ω∫a\"æô!\ÁΩ(É<\…\„¸Ωœ©\'=cÏΩÜ¸==á;’Ω∑\”mΩ[$Ö=<+©Ωº¥∫Ωe/Ω','data/faces/22/31802930620044189de51e6c34a780be.jpg',22,'2026-12-21 01:42:07'),(3,22,_binary 'Ç\"æ\'b©=\Ã|3>M Ω/\ˆÖ>\Œ\◊\œ=\…=î¿eΩ»ë!Ω:I\Ã<e\ÌÆΩ¿z\„=	öπ=\Îßf=\ƒi\0>p\“>˘\ŸV<$\ˆZæ&ΩØÅπΩ5ß\·ª¡\‹)ºá™jæÄì%Ω>(!ºFp\r>-\rΩ£=NΩ¸\ıB=\ÿmçΩ\Ê\€ÊΩÑ\ÃR<r˝2Ωwvfæà\Úì<\Óz¥ª\ﬁ\„∫$~z=C?[Ω¿3eΩú\√1Ω\\\∆Ω\»\¬\Ê∫\0Q>iê+=à<\ﬂSóΩ\"µΩ¡öK=Cí\‰=å\›=\ƒ6MΩ\◊s>e˛=\ÃÕ£ºTnº2TWΩñÇvΩ8\ÓæÇå+Ωjy\"=S™£=Ω≤+ΩkHô=Ñ5≠=öl\"ª@M≠=Qí2> ˇ∞Ω>•ÅΩñ>\·\—>lø>#g`Ω5\Ë\r>\Ó>x¡Wº?\«æmY=∏m\…=˚Ëóº\ÙuÜ<\rhâΩÆæ=N¥<c=\ ˛<\ÈA≠ΩX\Í\ı=Tµã<Tå>\Á\0=ª≤;]Phº-s:=ºH5ær@6∫X*Öº4†êº^Ωû\Ê	æ!\Ï	Ωµ8=]\"˙ΩG\‘æ†jΩãiΩ\‰:»Ω\Â{ Ω)r2Ω•VÇº^4∞ΩˇE¡Ω˘ø≤Ω◊ºΩ“ß\"ΩLvΩ´æ\ÚΩ\‡é\\Ω\‘1Ω\ﬂy;\n/òºàO⁄ºê)=‹ßæú\+æú\Ò-Ω','data/faces/22/03459dd10b844e5cad20d5b4d64ae43f.jpg',22,'2026-12-21 01:42:07');
/*!40000 ALTER TABLE `member_faces` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `member_memberships`
--

DROP TABLE IF EXISTS `member_memberships`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `member_memberships` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `package_id` int NOT NULL,
  `transaction_id` int DEFAULT NULL COMMENT 'FK ke transaksi pembelian',
  `membership_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL COMMENT 'Kode unik membership untuk QR',
  `start_date` date NOT NULL,
  `end_date` date DEFAULT NULL COMMENT 'NULL untuk visit-based',
  `visit_remaining` int DEFAULT NULL COMMENT 'Sisa visit untuk visit-based',
  `class_remaining` int DEFAULT NULL COMMENT 'Sisa kuota kelas',
  `status` enum('active','expired','frozen','cancelled') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'active',
  `frozen_at` datetime DEFAULT NULL,
  `frozen_until` date DEFAULT NULL,
  `freeze_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `cancelled_at` datetime DEFAULT NULL,
  `cancellation_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `auto_renew` tinyint(1) DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `membership_code` (`membership_code`),
  KEY `idx_member_membership_user` (`user_id`),
  KEY `idx_member_membership_status` (`status`),
  KEY `member_memberships_ibfk_2` (`package_id`),
  CONSTRAINT `member_memberships_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `member_memberships_ibfk_2` FOREIGN KEY (`package_id`) REFERENCES `membership_packages` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `member_memberships`
--

LOCK TABLES `member_memberships` WRITE;
/*!40000 ALTER TABLE `member_memberships` DISABLE KEYS */;
/*!40000 ALTER TABLE `member_memberships` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `member_pt_sessions`
--

DROP TABLE IF EXISTS `member_pt_sessions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `member_pt_sessions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `pt_package_id` int NOT NULL,
  `transaction_id` int DEFAULT NULL,
  `trainer_id` int DEFAULT NULL COMMENT 'Trainer yang dipilih',
  `total_sessions` int NOT NULL,
  `price_per_session` decimal(12,2) DEFAULT NULL,
  `used_sessions` int DEFAULT '0',
  `remaining_sessions` int GENERATED ALWAYS AS ((`total_sessions` - `used_sessions`)) STORED,
  `start_date` date NOT NULL,
  `expire_date` date NOT NULL,
  `status` enum('active','expired','completed') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'active',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_pt_session_user` (`user_id`),
  KEY `member_pt_sessions_ibfk_2` (`pt_package_id`),
  KEY `member_pt_sessions_ibfk_3` (`trainer_id`),
  CONSTRAINT `member_pt_sessions_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `member_pt_sessions_ibfk_2` FOREIGN KEY (`pt_package_id`) REFERENCES `pt_packages` (`id`),
  CONSTRAINT `member_pt_sessions_ibfk_3` FOREIGN KEY (`trainer_id`) REFERENCES `trainers` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `member_pt_sessions`
--

LOCK TABLES `member_pt_sessions` WRITE;
/*!40000 ALTER TABLE `member_pt_sessions` DISABLE KEYS */;
INSERT INTO `member_pt_sessions` (`id`, `user_id`, `pt_package_id`, `transaction_id`, `trainer_id`, `total_sessions`, `price_per_session`, `used_sessions`, `start_date`, `expire_date`, `status`, `created_at`, `updated_at`) VALUES (1,22,4,1,5,20,167500.00,2,'2026-12-21','2027-04-19','active','2026-12-21 13:47:13','2026-12-21 18:17:39');
/*!40000 ALTER TABLE `member_pt_sessions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `membership_packages`
--

DROP TABLE IF EXISTS `membership_packages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `membership_packages` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `package_type` enum('daily','weekly','monthly','quarterly','yearly','visit') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'monthly',
  `duration_days` int DEFAULT NULL COMMENT 'Durasi dalam hari (NULL untuk visit-based)',
  `visit_quota` int DEFAULT NULL COMMENT 'Jumlah visit untuk paket visit-based',
  `price` decimal(12,2) NOT NULL,
  `include_classes` tinyint(1) DEFAULT '0' COMMENT 'Apakah include akses kelas gratis',
  `class_quota` int DEFAULT NULL COMMENT 'Jumlah kelas gratis per periode (NULL = unlimited)',
  `facilities` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin COMMENT '["gym", "pool", "sauna", "locker"]',
  `is_active` tinyint(1) DEFAULT '1',
  `sort_order` int DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  CONSTRAINT `membership_packages_chk_1` CHECK (json_valid(`facilities`))
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `membership_packages`
--

LOCK TABLES `membership_packages` WRITE;
/*!40000 ALTER TABLE `membership_packages` DISABLE KEYS */;
INSERT INTO `membership_packages` VALUES (1,'Daily Pass','Akses gym 1 hari','daily',1,NULL,50000.00,0,NULL,'[\"gym\"]',1,1,'2026-01-29 13:19:04',NULL),(2,'Weekly Pass','Akses gym 7 hari','weekly',7,NULL,150000.00,0,NULL,'[\"gym\"]',1,2,'2026-01-29 13:19:04',NULL),(3,'Basic Monthly','Akses gym 1 bulan','monthly',30,NULL,300000.00,0,NULL,'[\"gym\"]',1,3,'2026-01-29 13:19:04',NULL),(4,'Premium Monthly','Akses gym + pool + sauna + KELAS UNLIMITED','monthly',30,NULL,500000.00,1,NULL,'[\"gym\", \"pool\", \"sauna\"]',1,4,'2026-01-29 13:19:04',NULL),(5,'VIP Monthly','All access + KELAS UNLIMITED','monthly',30,NULL,1000000.00,1,NULL,'[\"gym\", \"pool\", \"sauna\", \"locker\"]',1,5,'2026-01-29 13:19:04',NULL),(6,'Quarterly Basic','Akses gym 3 bulan','quarterly',90,NULL,800000.00,0,NULL,'[\"gym\"]',1,6,'2026-01-29 13:19:04',NULL),(7,'Yearly Basic','Akses gym 1 tahun + 48 kelas/tahun','yearly',365,NULL,2500000.00,1,48,'[\"gym\"]',1,7,'2026-01-29 13:19:04',NULL),(8,'10 Visit Pass','Akses gym 10 kali kunjungan','visit',NULL,10,400000.00,0,NULL,'[\"gym\"]',1,8,'2026-01-29 13:19:04',NULL),(9,'tes3',NULL,'monthly',5,NULL,10000.00,0,NULL,NULL,0,0,'2026-02-12 17:53:26','2026-02-13 00:14:19');
/*!40000 ALTER TABLE `membership_packages` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `notifications`
--

DROP TABLE IF EXISTS `notifications`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `notifications` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int DEFAULT NULL COMMENT 'Cabang terkait notifikasi',
  `user_id` int NOT NULL,
  `type` enum('info','success','warning','error','promo','reminder','billing') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'info',
  `title` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `message` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin COMMENT 'Additional data (link, action, dll)',
  `dedupe_key` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `is_read` tinyint(1) DEFAULT '0',
  `read_at` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_notifications_user_dedupe` (`user_id`,`dedupe_key`),
  KEY `idx_notification_branch` (`branch_id`),
  KEY `idx_notification_user` (`user_id`,`is_read`),
  KEY `idx_notifications_inbox` (`user_id`,`is_read`,`created_at`),
  CONSTRAINT `notifications_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL,
  CONSTRAINT `notifications_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `notifications_chk_1` CHECK (json_valid(`data`))
) ENGINE=InnoDB AUTO_INCREMENT=39 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `notifications`
--

LOCK TABLES `notifications` WRITE;
/*!40000 ALTER TABLE `notifications` DISABLE KEYS */;
INSERT INTO `notifications` VALUES (1,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261221-0001 sebesar Rp 3.886.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Sel, 22 Des 13:40.','{\"target\": \"transaction\", \"transaction_id\": 1}',NULL,1,'2026-12-21 13:47:53','2026-12-21 13:40:12'),(2,1,22,'success','Pembayaran disetujui','Pembayaran SI-JKT-261221-0001 (Rp 3.886.000) sudah diverifikasi. Paket kamu sudah aktif.','{\"target\": \"transaction\", \"transaction_id\": 1}',NULL,1,'2026-12-21 13:48:11','2026-12-21 13:47:13'),(3,1,27,'info','Booking PT baru','Yoga Nurrahman booking sesi PT Sen, 21 Des 15:00.','{\"target\": \"pt_booking\", \"booking_id\": 1}',NULL,0,NULL,'2026-12-21 14:00:29'),(4,1,27,'info','Booking PT baru','Yoga Nurrahman booking sesi PT Kam, 24 Des 07:00.','{\"target\": \"pt_booking\", \"booking_id\": 2}',NULL,0,NULL,'2026-12-21 14:01:00'),(5,1,22,'reminder','Sesi PT sebentar lagi','Sesi PT bersama Coach Dimas Saputra mulai Sen, 21 Des 15:00.','{\"target\": \"pt_booking\", \"booking_id\": 1}','pt_reminder:1',0,NULL,'2026-12-21 14:05:00'),(6,1,27,'reminder','Sesi PT berikutnya','Sesi PT dengan Yoga Nurrahman mulai Sen, 21 Des 15:00.','{\"target\": \"pt_booking\", \"booking_id\": 1}','pt_reminder:1',0,NULL,'2026-12-21 14:05:00'),(31,NULL,22,'info','Poin bertambah','+512.000 poin: Saldo Awal','{\"target\": \"points\"}',NULL,0,NULL,'2026-12-22 03:22:04'),(32,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0004 sebesar Rp 46.400 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:21.','{\"target\": \"transaction\", \"transaction_id\": 6}',NULL,0,NULL,'2026-12-22 09:21:25'),(33,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0005 sebesar Rp 58.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:24.','{\"target\": \"transaction\", \"transaction_id\": 7}',NULL,0,NULL,'2026-12-22 09:24:35'),(34,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0006 sebesar Rp 928.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:26.','{\"target\": \"transaction\", \"transaction_id\": 8}',NULL,0,NULL,'2026-12-22 09:26:49'),(35,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0007 sebesar Rp 870.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:27.','{\"target\": \"transaction\", \"transaction_id\": 9}',NULL,0,NULL,'2026-12-22 09:27:32'),(36,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0008 sebesar Rp 928.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:30.','{\"target\": \"transaction\", \"transaction_id\": 10}',NULL,0,NULL,'2026-12-22 09:30:47'),(37,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0009 sebesar Rp 58.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:31.','{\"target\": \"transaction\", \"transaction_id\": 11}',NULL,0,NULL,'2026-12-22 09:31:50'),(38,1,22,'billing','Selesaikan pembayaran','Transaksi SI-JKT-261222-0010 sebesar Rp 58.000 menunggu pembayaran. Bayar dan kirim bukti sebelum Rab, 23 Des 09:33.','{\"target\": \"transaction\", \"transaction_id\": 12}',NULL,0,NULL,'2026-12-22 09:33:19');
/*!40000 ALTER TABLE `notifications` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `otp_verifications`
--

DROP TABLE IF EXISTS `otp_verifications`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `otp_verifications` (
  `otp_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int DEFAULT NULL,
  `otp_type` enum('registration','registration_verification','password_reset','email_verification','phone_verification','transaction','two_factor_auth','login_verification','transaction_verification') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `contact_type` enum('email','phone') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `contact_value` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `otp_code` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `attempts` int NOT NULL DEFAULT '0',
  `is_used` tinyint(1) DEFAULT '0',
  `is_expired` tinyint(1) DEFAULT '0',
  `expires_at` datetime NOT NULL,
  `used_at` datetime DEFAULT NULL,
  `metadata` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`otp_id`),
  KEY `idx_otp_contact` (`contact_value`,`otp_type`),
  KEY `otp_verifications_ibfk_1` (`user_id`),
  KEY `idx_otp_contact_created` (`contact_value`,`otp_type`,`created_at`),
  CONSTRAINT `otp_verifications_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `otp_verifications_chk_1` CHECK (json_valid(`metadata`))
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `otp_verifications`
--

LOCK TABLES `otp_verifications` WRITE;
/*!40000 ALTER TABLE `otp_verifications` DISABLE KEYS */;
INSERT INTO `otp_verifications` VALUES (1,NULL,'registration_verification','email','yoga.nurrahman@gmail.com','105d55743f89dfd10fefbc09b4d2374ccd721afcc2a5334c31d3c3b8e4292789',0,0,1,'2026-12-21 07:19:32',NULL,NULL,'2026-12-21 14:09:31'),(2,NULL,'registration_verification','email','yoga.nurrahman@gmail.com','fbdd5bd4315a80ba7ae062f587114a00125ead8562c1b74358a2e799deaef25c',0,0,0,'2026-12-21 07:46:29',NULL,NULL,'2026-12-21 14:36:28');
/*!40000 ALTER TABLE `otp_verifications` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payment_gateway_sessions`
--

DROP TABLE IF EXISTS `payment_gateway_sessions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payment_gateway_sessions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `purpose` enum('transaction') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'transaction',
  `reference_id` int NOT NULL,
  `gateway` enum('midtrans') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'midtrans',
  `gateway_order_id` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `amount` decimal(14,2) NOT NULL,
  `status` enum('pending','paid','failed','expired','cancelled','needs_refund') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'pending',
  `snap_token` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `redirect_url` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `payment_type` varchar(40) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `gateway_transaction_id` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `gateway_status` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `expires_at` datetime DEFAULT NULL,
  `paid_at` datetime DEFAULT NULL,
  `note` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_pgs_gateway_order` (`gateway_order_id`),
  KEY `idx_pgs_ref` (`purpose`,`reference_id`,`status`)
) ENGINE=InnoDB AUTO_INCREMENT=12 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payment_gateway_sessions`
--

LOCK TABLES `payment_gateway_sessions` WRITE;
/*!40000 ALTER TABLE `payment_gateway_sessions` DISABLE KEYS */;
INSERT INTO `payment_gateway_sessions` VALUES (1,'transaction',4,'midtrans','SI-JKT-261222-0002-1797904902738',580000.00,'cancelled','bf127cc4-5d42-4f95-ba37-121d95d2172c','https://app.sandbox.midtrans.com/snap/v4/redirection/bf127cc4-5d42-4f95-ba37-121d95d2172c','bank_transfer','1f3e4681-7431-401d-b621-7c0f92886a7b','pending','2026-12-23 09:01:42',NULL,NULL,1,'2026-12-22 09:01:43','2026-12-22 09:02:33'),(2,'transaction',4,'midtrans','SI-JKT-261222-0002-1797904953742',580000.00,'cancelled','db8a17cb-47f5-47a1-8c71-22aab30e3fcf','https://app.sandbox.midtrans.com/snap/v4/redirection/db8a17cb-47f5-47a1-8c71-22aab30e3fcf',NULL,NULL,NULL,'2026-12-23 09:01:42',NULL,NULL,1,'2026-12-22 09:02:34','2026-12-22 09:02:35'),(3,'transaction',4,'midtrans','SI-JKT-261222-0002-1797904955067',580000.00,'cancelled','c7d526bd-6e11-4f34-8584-db06be9c884c','https://app.sandbox.midtrans.com/snap/v4/redirection/c7d526bd-6e11-4f34-8584-db06be9c884c',NULL,NULL,NULL,'2026-12-23 09:01:42',NULL,NULL,1,'2026-12-22 09:02:35','2026-12-22 09:06:16'),(4,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905186529',644960.00,'cancelled','a3f073f8-69ba-4182-bdf3-744a9096a285','https://app.sandbox.midtrans.com/snap/v4/redirection/a3f073f8-69ba-4182-bdf3-744a9096a285',NULL,NULL,NULL,'2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:06:27','2026-12-22 09:09:50'),(5,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905390891',644960.00,'cancelled','811ec815-697d-437e-bddb-a5974405dd14','https://app.sandbox.midtrans.com/snap/v4/redirection/811ec815-697d-437e-bddb-a5974405dd14','bank_transfer','df9f6c9b-2835-407b-8523-2693749924e1','pending','2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:09:51','2026-12-22 09:11:19'),(6,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905479882',644960.00,'cancelled','17e3e063-85b1-4da7-ad85-cf047f49f642','https://app.sandbox.midtrans.com/snap/v4/redirection/17e3e063-85b1-4da7-ad85-cf047f49f642',NULL,NULL,NULL,'2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:11:20','2026-12-22 09:11:20'),(7,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905480864',644960.00,'cancelled','f3b277c2-0861-4ad5-b857-96a513fe9870','https://app.sandbox.midtrans.com/snap/v4/redirection/f3b277c2-0861-4ad5-b857-96a513fe9870',NULL,NULL,NULL,'2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:11:21','2026-12-22 09:13:53'),(8,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905633587',644960.00,'cancelled','4b6ce94b-84a6-49b3-aa8d-540d7f9bb43d','https://app.sandbox.midtrans.com/snap/v4/redirection/4b6ce94b-84a6-49b3-aa8d-540d7f9bb43d',NULL,NULL,NULL,'2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:13:54','2026-12-22 09:14:08'),(9,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905648144',644960.00,'cancelled','8a27a108-b976-4f16-80c8-fe1367b82291','https://app.sandbox.midtrans.com/snap/v4/redirection/8a27a108-b976-4f16-80c8-fe1367b82291',NULL,NULL,NULL,'2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:14:08','2026-12-22 09:18:16'),(10,'transaction',5,'midtrans','SI-JKT-261222-0003-1797905896219',644960.00,'pending','bde32d91-917c-420f-9282-0a0ba04f2ddb','https://app.sandbox.midtrans.com/snap/v4/redirection/bde32d91-917c-420f-9282-0a0ba04f2ddb',NULL,NULL,NULL,'2026-12-23 09:06:26',NULL,NULL,1,'2026-12-22 09:18:16',NULL),(11,'transaction',6,'midtrans','SI-JKT-261222-0004-1797906112549',46400.00,'cancelled','1ba1a703-bc71-4065-95be-f5d0d25fefac','https://app.sandbox.midtrans.com/snap/v4/redirection/1ba1a703-bc71-4065-95be-f5d0d25fefac',NULL,NULL,NULL,'2026-12-23 09:21:25',NULL,NULL,22,'2026-12-22 09:21:53','2026-12-22 09:24:21');
/*!40000 ALTER TABLE `payment_gateway_sessions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payment_methods`
--

DROP TABLE IF EXISTS `payment_methods`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payment_methods` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `type` enum('card','bank_account','ewallet') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `provider` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'visa, mastercard, bca, gopay',
  `masked_number` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT '**** **** **** 1234',
  `holder_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `token` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Token dari payment gateway',
  `is_default` tinyint(1) DEFAULT '0',
  `expires_at` date DEFAULT NULL COMMENT 'Untuk kartu kredit',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_payment_method_user` (`user_id`),
  CONSTRAINT `payment_methods_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payment_methods`
--

LOCK TABLES `payment_methods` WRITE;
/*!40000 ALTER TABLE `payment_methods` DISABLE KEYS */;
INSERT INTO `payment_methods` VALUES (1,7,'card','visa','**** **** **** 4242','SITI RAHAYU','tok_visa_siti_001',1,'2028-12-31',1,'2026-01-02 15:00:00',NULL);
/*!40000 ALTER TABLE `payment_methods` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payment_option_accounts`
--

DROP TABLE IF EXISTS `payment_option_accounts`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payment_option_accounts` (
  `payment_option_id` int NOT NULL,
  `branch_id` int NOT NULL,
  `account_id` int NOT NULL,
  PRIMARY KEY (`payment_option_id`,`branch_id`),
  KEY `pma_branch_fk` (`branch_id`),
  KEY `pma_account_fk` (`account_id`),
  CONSTRAINT `pma_account_fk` FOREIGN KEY (`account_id`) REFERENCES `fin_accounts` (`id`) ON DELETE CASCADE,
  CONSTRAINT `pma_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE CASCADE,
  CONSTRAINT `pma_method_fk` FOREIGN KEY (`payment_option_id`) REFERENCES `payment_options` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payment_option_accounts`
--

LOCK TABLES `payment_option_accounts` WRITE;
/*!40000 ALTER TABLE `payment_option_accounts` DISABLE KEYS */;
INSERT INTO `payment_option_accounts` VALUES (1,1,5),(1,2,6),(1,3,7);
/*!40000 ALTER TABLE `payment_option_accounts` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payment_options`
--

DROP TABLE IF EXISTS `payment_options`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payment_options` (
  `id` int NOT NULL AUTO_INCREMENT,
  `code` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `name` varchar(60) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `icon` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'other',
  `instructions` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `default_account_id` int DEFAULT NULL,
  `show_pos` tinyint(1) NOT NULL DEFAULT '1',
  `show_member` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `sort_order` int NOT NULL DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_payment_options_code` (`code`),
  KEY `payment_options_account_fk` (`default_account_id`),
  CONSTRAINT `payment_options_account_fk` FOREIGN KEY (`default_account_id`) REFERENCES `fin_accounts` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=16 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payment_options`
--

LOCK TABLES `payment_options` WRITE;
/*!40000 ALTER TABLE `payment_options` DISABLE KEYS */;
INSERT INTO `payment_options` VALUES (1,'cash','Tunai','cash',NULL,1,1,1,1,3,'2026-12-22 04:16:27','2026-12-22 09:31:30'),(2,'qris','Midtrans','wallet',NULL,4,1,1,1,1,'2026-12-22 04:16:27','2026-12-22 09:32:55'),(3,'transfer','Transfer Bank','bank',NULL,2,1,1,1,2,'2026-12-22 04:16:27','2026-12-22 09:32:55');
/*!40000 ALTER TABLE `payment_options` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `permissions`
--

DROP TABLE IF EXISTS `permissions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `permissions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=81 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `permissions`
--

LOCK TABLES `permissions` WRITE;
/*!40000 ALTER TABLE `permissions` DISABLE KEYS */;
INSERT INTO `permissions` VALUES (1,'user.view','Lihat daftar user','2026-01-29 13:19:04',NULL),(2,'user.create','Buat user baru','2026-01-29 13:19:04',NULL),(3,'user.update','Update data user','2026-01-29 13:19:04',NULL),(4,'user.delete','Hapus user','2026-01-29 13:19:04',NULL),(5,'role.view','Lihat daftar role','2026-01-29 13:19:04',NULL),(6,'role.create','Buat role baru','2026-01-29 13:19:04',NULL),(7,'role.update','Update role','2026-01-29 13:19:04',NULL),(8,'role.delete','Hapus role','2026-01-29 13:19:04',NULL),(9,'permission.view','Lihat daftar permission','2026-01-29 13:19:04',NULL),(10,'permission.create','Buat permission baru','2026-01-29 13:19:04',NULL),(11,'permission.update','Update permission','2026-01-29 13:19:04',NULL),(12,'permission.delete','Hapus permission','2026-01-29 13:19:04',NULL),(13,'member.view','Lihat daftar member','2026-01-29 13:19:04',NULL),(14,'member.create','Daftarkan member baru','2026-01-29 13:19:04',NULL),(15,'member.update','Update data member','2026-01-29 13:19:04',NULL),(16,'member.delete','Hapus member','2026-01-29 13:19:04',NULL),(17,'package.view','Lihat paket membership','2026-01-29 13:19:04',NULL),(18,'package.create','Buat paket membership','2026-01-29 13:19:04',NULL),(19,'package.update','Update paket membership','2026-01-29 13:19:04',NULL),(20,'package.delete','Hapus paket membership','2026-01-29 13:19:04',NULL),(21,'trainer.view','Lihat daftar trainer','2026-01-29 13:19:04',NULL),(22,'trainer.create','Tambah trainer baru','2026-01-29 13:19:04',NULL),(23,'trainer.update','Update data trainer','2026-01-29 13:19:04',NULL),(24,'trainer.delete','Hapus trainer','2026-01-29 13:19:04',NULL),(25,'class.view','Lihat jadwal kelas','2026-01-29 13:19:04',NULL),(26,'class.create','Buat kelas baru','2026-01-29 13:19:04',NULL),(27,'class.update','Update jadwal kelas','2026-01-29 13:19:04',NULL),(28,'class.delete','Hapus kelas','2026-01-29 13:19:04',NULL),(29,'transaction.view','Lihat transaksi','2026-01-29 13:19:04',NULL),(30,'transaction.create','Buat transaksi baru','2026-01-29 13:19:04',NULL),(31,'transaction.update','Update transaksi','2026-01-29 13:19:04',NULL),(32,'transaction.delete','Hapus transaksi','2026-01-29 13:19:04',NULL),(33,'product.view','Lihat daftar produk','2026-01-29 13:19:04',NULL),(34,'product.create','Tambah produk baru','2026-01-29 13:19:04',NULL),(35,'product.update','Update produk','2026-01-29 13:19:04',NULL),(36,'product.delete','Hapus produk','2026-01-29 13:19:04',NULL),(37,'checkin.view','Lihat history check-in','2026-01-29 13:19:04',NULL),(38,'checkin.create','Manual check-in member','2026-01-29 13:19:04',NULL),(39,'report.view','Lihat laporan','2026-01-29 13:19:04',NULL),(40,'promo.view','Lihat daftar promo','2026-01-29 13:19:04',NULL),(41,'promo.create','Buat promo baru','2026-01-29 13:19:04',NULL),(42,'promo.update','Update promo','2026-01-29 13:19:04',NULL),(43,'promo.delete','Hapus promo','2026-01-29 13:19:04',NULL),(44,'settings.view','Lihat pengaturan','2026-01-29 13:19:04',NULL),(45,'settings.update','Update pengaturan','2026-01-29 13:19:04',NULL),(46,'branch.view','Lihat daftar cabang','2026-01-29 13:19:04',NULL),(47,'branch.create','Buat cabang baru','2026-01-29 13:19:04',NULL),(48,'branch.update','Update cabang','2026-01-29 13:19:04',NULL),(49,'branch.delete','Hapus cabang','2026-01-29 13:19:04',NULL),(50,'image.view','Melihat daftar gambar','2026-02-04 15:21:46',NULL),(51,'image.create','Upload gambar baru','2026-02-04 15:21:46',NULL),(52,'image.update','Edit metadata/file gambar','2026-02-04 15:21:46',NULL),(53,'image.delete','Hapus gambar','2026-02-04 15:21:46',NULL),(54,'checkin.update','Force checkout member','2026-12-19 15:35:18',NULL),(57,'pt.view','Lihat sesi & booking PT','2026-12-20 21:41:30',NULL),(58,'pt.manage','Kelola booking PT: booking untuk member, hadir/no-show/batal, ganti trainer','2026-12-20 21:41:30',NULL),(59,'pt.package','Kelola paket PT (buat, ubah, hapus)','2026-12-20 21:41:30',NULL),(63,'class.book','Kelola booking kelas: booking untuk member, hadir/no-show/batal','2026-12-21 10:23:46',NULL),(65,'transaction.approve','Setujui / tolak pembayaran transaksi (bukan refund)','2026-12-21 10:29:08',NULL),(67,'branch.closure','Kelola tanggal tutup / libur cabang','2026-12-21 16:33:35',NULL),(69,'quota.adjust','Sesuaikan kuota PT / kelas member secara manual','2026-12-21 17:17:55',NULL),(71,'points.adjust','Tambah / kurangi poin member secara manual','2026-12-22 02:51:13',NULL),(72,'finance.view','Lihat keuangan & laporan','2026-12-22 04:16:27',NULL),(73,'finance.manage','Kelola keuangan: catat, batalkan, pengaturan akun & metode bayar','2026-12-22 04:16:27',NULL),(74,'finance.petty_cash','Catat uang keluar kas kecil cabang sendiri','2026-12-22 04:16:27',NULL);
/*!40000 ALTER TABLE `permissions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `point_ledger`
--

DROP TABLE IF EXISTS `point_ledger`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `point_ledger` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `type` enum('earn','redeem','return','clawback','expire','adjust','referral') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `delta` int NOT NULL,
  `balance_after` int NOT NULL,
  `remaining` int NOT NULL DEFAULT '0',
  `expires_at` date DEFAULT NULL,
  `expiry_notified` tinyint(1) NOT NULL DEFAULT '0',
  `transaction_id` int DEFAULT NULL,
  `referral_id` int DEFAULT NULL,
  `note` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_point_ledger_user` (`user_id`,`id`),
  KEY `idx_point_ledger_lots` (`user_id`,`remaining`,`expires_at`),
  KEY `idx_point_ledger_trx` (`transaction_id`),
  KEY `idx_point_ledger_expiry` (`expires_at`,`remaining`),
  KEY `point_ledger_actor_fk` (`created_by`),
  CONSTRAINT `point_ledger_actor_fk` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `point_ledger_user_fk` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `point_ledger`
--

LOCK TABLES `point_ledger` WRITE;
/*!40000 ALTER TABLE `point_ledger` DISABLE KEYS */;
INSERT INTO `point_ledger` VALUES (1,22,'adjust',512000,512000,512000,'2027-12-22',0,NULL,NULL,'Saldo Awal',1,'2026-12-22 03:22:04');
/*!40000 ALTER TABLE `point_ledger` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `product_categories`
--

DROP TABLE IF EXISTS `product_categories`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `product_categories` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `image` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `is_active` tinyint(1) DEFAULT '1',
  `sort_order` int DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=9 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `product_categories`
--

LOCK TABLES `product_categories` WRITE;
/*!40000 ALTER TABLE `product_categories` DISABLE KEYS */;
INSERT INTO `product_categories` VALUES (1,'Supplements','Suplemen fitness dan kesehatan',NULL,1,1,'2026-01-29 13:19:05',NULL),(2,'Beverages','Minuman dan shake',NULL,1,2,'2026-01-29 13:19:05',NULL),(3,'Snacks','Snack sehat dan energy bar',NULL,1,3,'2026-01-29 13:19:05',NULL),(4,'Apparel','Baju dan perlengkapan olahraga',NULL,1,4,'2026-01-29 13:19:05',NULL),(5,'Accessories','Aksesoris gym',NULL,1,5,'2026-01-29 13:19:05',NULL),(6,'Rental','Penyewaan perlengkapan',NULL,1,6,'2026-01-29 13:19:05',NULL);
/*!40000 ALTER TABLE `product_categories` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `product_cost_changes`
--

DROP TABLE IF EXISTS `product_cost_changes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `product_cost_changes` (
  `id` int NOT NULL AUTO_INCREMENT,
  `product_id` int NOT NULL,
  `branch_id` int NOT NULL,
  `quantity` int NOT NULL,
  `old_cost` decimal(12,2) NOT NULL,
  `new_cost` decimal(12,2) NOT NULL,
  `changed_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_cost_changes_product` (`product_id`,`id`),
  CONSTRAINT `cost_changes_product_fk` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `product_cost_changes`
--

LOCK TABLES `product_cost_changes` WRITE;
/*!40000 ALTER TABLE `product_cost_changes` DISABLE KEYS */;
/*!40000 ALTER TABLE `product_cost_changes` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `product_stock_logs`
--

DROP TABLE IF EXISTS `product_stock_logs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `product_stock_logs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL COMMENT 'Cabang tempat perubahan stock',
  `product_id` int NOT NULL,
  `type` enum('in','out','adjustment') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `quantity` int NOT NULL,
  `stock_before` int NOT NULL,
  `stock_after` int NOT NULL,
  `reference_type` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'transaction, purchase_order, adjustment',
  `reference_id` int DEFAULT NULL,
  `notes` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `fin_account_id` int DEFAULT NULL,
  `fin_amount` decimal(14,2) DEFAULT NULL,
  `unit_cost` decimal(12,2) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_stock_log_branch` (`branch_id`),
  KEY `idx_stock_log_product` (`product_id`),
  KEY `product_stock_logs_ibfk_2` (`created_by`),
  CONSTRAINT `product_stock_logs_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `product_stock_logs_ibfk_1` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE CASCADE,
  CONSTRAINT `product_stock_logs_ibfk_2` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `product_stock_logs`
--

LOCK TABLES `product_stock_logs` WRITE;
/*!40000 ALTER TABLE `product_stock_logs` DISABLE KEYS */;
INSERT INTO `product_stock_logs` VALUES (1,1,2,'out',2,100,98,'transaction',2,NULL,3,'2026-12-21 13:46:58',NULL,NULL,180000.00),(2,1,14,'out',3,40,37,'transaction',2,NULL,3,'2026-12-21 13:46:58',NULL,NULL,15000.00),(3,1,13,'out',2,60,58,'transaction',2,NULL,3,'2026-12-21 13:46:58',NULL,NULL,18000.00),(4,1,11,'out',1,30,29,'transaction',2,NULL,3,'2026-12-21 13:46:58',NULL,NULL,200000.00);
/*!40000 ALTER TABLE `product_stock_logs` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `products`
--

DROP TABLE IF EXISTS `products`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `products` (
  `id` int NOT NULL AUTO_INCREMENT,
  `category_id` int DEFAULT NULL,
  `sku` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `price` decimal(12,2) NOT NULL,
  `cost_price` decimal(12,2) DEFAULT NULL COMMENT 'Harga modal',
  `is_rental` tinyint(1) DEFAULT '0' COMMENT 'Produk rental (towel, locker)',
  `rental_duration` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'per_day, per_visit',
  `image` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `sku` (`sku`),
  KEY `idx_product_category` (`category_id`),
  CONSTRAINT `products_ibfk_1` FOREIGN KEY (`category_id`) REFERENCES `product_categories` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=21 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `products`
--

LOCK TABLES `products` WRITE;
/*!40000 ALTER TABLE `products` DISABLE KEYS */;
INSERT INTO `products` VALUES (1,1,'SUP-WHEY-001','Whey Protein 1kg','Whey protein isolate',350000.00,280000.00,0,NULL,NULL,1,'2026-01-29 13:19:05','2026-01-29 13:19:05'),(2,1,'SUP-BCAA-001','BCAA 300g','Branched-chain amino acids',250000.00,180000.00,0,NULL,NULL,1,'2026-01-29 13:19:05','2026-02-12 17:10:52'),(3,2,'BEV-SHAKE-001','Protein Shake','Ready to drink protein shake',35000.00,20000.00,0,NULL,NULL,1,'2026-01-29 13:19:05','2026-12-21 12:01:40'),(4,2,'BEV-WATER-001','Mineral Water 600ml','Air mineral',8000.00,4000.00,0,NULL,NULL,1,'2026-01-29 13:19:05','2026-01-29 13:19:05'),(5,3,'SNK-BAR-001','Energy Bar','High protein energy bar',25000.00,15000.00,0,NULL,NULL,1,'2026-01-29 13:19:05','2026-01-29 13:19:05'),(6,4,'APP-SHIRT-001','Gym T-Shirt','Kaos olahraga',150000.00,80000.00,0,NULL,NULL,1,'2026-01-29 13:19:05',NULL),(7,5,'ACC-GLOVE-001','Gym Gloves','Sarung tangan gym',120000.00,60000.00,0,NULL,NULL,1,'2026-01-29 13:19:05',NULL),(8,6,'RNT-TOWEL-001','Towel Rental','Sewa handuk',10000.00,2000.00,1,'per_visit',NULL,1,'2026-01-29 13:19:05','2026-01-31 20:35:26'),(9,6,'RNT-LOCKER-001','Locker Rental','Sewa locker harian',15000.00,0.00,1,'per_day',NULL,1,'2026-01-29 13:19:05','2026-02-12 17:17:44'),(10,1,'SUP-WHEY-ISO-2KG','Whey Protein Isolate Premium Rasa Cokelat Vanilla 2kg','Contoh produk dengan nama panjang untuk uji tampilan',750000.00,600000.00,0,NULL,NULL,1,'2026-12-20 10:57:43',NULL),(11,1,'SUP-CREA-001','Creatine Monohydrate 300g','Creatine monohydrate murni untuk membantu meningkatkan kekuatan dan performa saat latihan beban. Larutkan 1 scoop (5g) dengan air setiap hari.',280000.00,200000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(12,1,'SUP-PRE-001','Pre-Workout 250g','Suplemen pre-workout untuk menambah energi dan fokus. Konsumsi 20-30 menit sebelum latihan.',320000.00,230000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(13,2,'BEV-ELEC-001','Electrolyte Drink Mix (5 Sachet)','Minuman elektrolit bubuk untuk mengganti cairan dan mineral yang hilang saat berkeringat. Satu sachet untuk 500ml air.',30000.00,18000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(14,2,'BEV-COFFEE-001','Cold Brew Coffee 250ml','Kopi cold brew dingin rendah gula, cocok sebagai booster energi sebelum latihan.',28000.00,15000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(15,3,'SNK-COOKIE-001','Protein Cookies (isi 3)','Cookies oatmeal tinggi protein dengan chocolate chip. Camilan sehat setelah latihan.',30000.00,18000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(16,4,'APP-SHORT-001','Training Shorts','Celana pendek olahraga berbahan ringan dan cepat kering dengan pinggang elastis. Tersedia ukuran S-XL.',135000.00,70000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(17,5,'ACC-SHAKER-001','Shaker Bottle 700ml','Botol shaker 700ml dengan penyaring, anti bocor dan bebas BPA. Cocok untuk protein shake dan minuman suplemen.',85000.00,40000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(18,5,'ACC-BAND-001','Resistance Band Set','Set resistance band 5 tingkat kekuatan untuk latihan kekuatan, pemanasan, dan rehabilitasi di mana saja.',175000.00,90000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(19,5,'ACC-MAT-001','Yoga Mat 6mm','Matras yoga tebal 6mm, anti-slip, dan nyaman untuk yoga, pilates, maupun latihan lantai.',250000.00,140000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL),(20,5,'ACC-ROPE-001','Jump Rope','Tali skipping dengan pegangan ergonomis dan panjang yang bisa diatur. Latihan kardio praktis.',65000.00,30000.00,0,NULL,NULL,1,'2026-12-20 13:00:56',NULL);
/*!40000 ALTER TABLE `products` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `promos`
--

DROP TABLE IF EXISTS `promos`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `promos` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `promo_type` enum('percentage','fixed','free_item') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `discount_value` decimal(12,2) DEFAULT '0.00',
  `min_purchase` decimal(12,2) DEFAULT '0.00' COMMENT 'Minimum pembelian',
  `max_discount` decimal(12,2) DEFAULT NULL COMMENT 'Maksimum potongan (untuk percentage)',
  `applicable_to` enum('all','membership','class','pt','product') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'all',
  `applicable_items` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin COMMENT 'Specific item IDs',
  `start_date` datetime NOT NULL,
  `end_date` datetime NOT NULL,
  `usage_limit` int DEFAULT NULL COMMENT 'Total penggunaan maksimal',
  `usage_count` int DEFAULT '0',
  `per_user_limit` int DEFAULT '1' COMMENT 'Penggunaan per user',
  `new_member_only` tinyint(1) DEFAULT '0',
  `member_only` tinyint(1) DEFAULT '0',
  `is_stackable` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  CONSTRAINT `promos_chk_1` CHECK (json_valid(`applicable_items`))
) ENGINE=InnoDB AUTO_INCREMENT=24 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `promos`
--

LOCK TABLES `promos` WRITE;
/*!40000 ALTER TABLE `promos` DISABLE KEYS */;
INSERT INTO `promos` VALUES (1,'Class Pass Promo','Diskon 20% untuk pembelian Class Pass','percentage',20.00,100000.00,100000.00,'class',NULL,'2026-01-01 00:00:00','2026-01-31 23:59:59',100,0,1,0,0,1,1,'2026-01-01 00:00:00','2026-12-19 21:16:49'),(2,'Welcome New Member','Diskon 15% untuk member baru yang membeli membership pertama','percentage',15.00,200000.00,150000.00,'membership',NULL,'2026-01-01 00:00:00','2026-06-30 23:59:59',200,0,1,0,0,1,1,'2026-01-01 00:00:00','2026-12-19 21:16:49'),(3,'Promo Suplemen & Produk','Diskon 10% untuk semua produk di shop','percentage',10.00,50000.00,50000.00,'product','[2, 1]','2026-02-01 00:00:00','2026-02-28 23:59:59',150,0,2,0,0,1,1,'2026-02-01 00:00:00','2026-12-19 21:16:49'),(4,'PT Bundling Bonus','Potongan Rp 500.000 untuk pembelian paket PT 10 sesi atau lebih','fixed',500000.00,2000000.00,NULL,'pt',NULL,'2026-02-01 00:00:00','2026-03-31 23:59:59',50,0,1,0,0,1,1,'2026-02-01 00:00:00','2026-12-19 21:16:49'),(5,'Valentine Fit Deal','Diskon 25% untuk semua layanan di Moolai Gym, spesial Valentine!','percentage',25.00,100000.00,250000.00,'all',NULL,'2026-02-10 00:00:00','2026-02-16 23:59:59',300,0,1,0,0,1,1,'2026-02-10 00:00:00',NULL),(6,'Promo Ramadhan','Diskon 30% membership selama bulan Ramadhan','percentage',30.00,200000.00,300000.00,'membership',NULL,'2026-03-01 00:00:00','2026-03-31 23:59:59',500,0,1,0,0,1,1,'2026-02-01 00:00:00',NULL),(7,'Promo Tahun Baru','Diskon 20% semua layanan untuk tahun baru','percentage',20.00,100000.00,200000.00,'all',NULL,'2025-12-25 00:00:00','2025-12-31 23:59:59',100,0,1,0,0,1,0,'2025-12-20 00:00:00','2026-12-19 21:16:49'),(18,'Promo Akhir Tahun','Diskon 20% untuk semua paket membership. Berlaku 20 Des 2026 - 5 Jan 2027, kuota terbatas. Tidak bisa digabung dengan promo/voucher lain pada paket membership yang sama √¢‚Ç¨‚Äù item lain di keranjang tetap bisa pakai promo.','percentage',20.00,0.00,300000.00,'membership',NULL,'2026-12-20 00:00:00','2027-01-05 23:59:59',500,0,1,0,0,0,1,'2026-12-20 22:18:24','2026-12-21 09:47:29'),(19,'Hemat Class Pass','Diskon 15% untuk semua paket class pass. Bisa digabung dengan promo & voucher lain.','percentage',15.00,0.00,150000.00,'class',NULL,'2026-12-20 00:00:00','2027-01-31 23:59:59',300,0,1,0,0,1,1,'2026-12-20 23:29:31','2026-12-21 09:47:29'),(20,'PT Starter Pack','Potongan Rp150.000 untuk paket PT minimal Rp1.000.000. Tidak bisa digabung dengan promo/voucher lain pada paket PT yang sama √¢‚Ç¨‚Äù item lain di keranjang tetap bisa pakai promo.','fixed',150000.00,1000000.00,NULL,'pt',NULL,'2026-12-20 00:00:00','2027-01-31 23:59:59',100,1,1,0,0,0,1,'2026-12-20 23:29:31','2026-12-21 13:47:12'),(21,'Belanja Suplemen','Diskon 10% untuk produk di Toko, minimal belanja produk Rp100.000. Bisa digabung dengan promo & voucher lain.','percentage',10.00,100000.00,50000.00,'product',NULL,'2026-12-20 00:00:00','2027-01-15 23:59:59',200,0,2,0,0,1,1,'2026-12-20 23:29:31','2026-12-21 09:47:29'),(22,'Welcome Member Baru','Diskon tambahan 10% membership untuk member yang belum pernah bertransaksi. Bisa digabung, kecuali dengan promo membership yang tidak bisa digabung.','percentage',10.00,0.00,100000.00,'membership',NULL,'2026-12-20 00:00:00','2027-03-31 23:59:59',500,0,1,1,0,1,1,'2026-12-20 23:29:31','2026-12-21 09:47:29'),(23,'Bonus Belanja Akhir Tahun','Potongan Rp50.000 untuk total belanja minimal Rp750.000, semua item. Potongan dibagi proporsional ke tiap item di keranjang.','fixed',50000.00,750000.00,NULL,'all',NULL,'2026-12-20 00:00:00','2027-01-05 23:59:59',200,0,1,0,0,1,1,'2026-12-20 23:29:31','2026-12-21 09:47:29');
/*!40000 ALTER TABLE `promos` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `pt_bookings`
--

DROP TABLE IF EXISTS `pt_bookings`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `pt_bookings` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL COMMENT 'Cabang tempat PT session',
  `member_pt_session_id` int NOT NULL,
  `user_id` int NOT NULL,
  `trainer_id` int NOT NULL,
  `booking_date` date NOT NULL,
  `start_time` time NOT NULL,
  `end_time` time NOT NULL,
  `status` enum('booked','attended','cancelled','no_show') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'booked',
  `notes` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `cancelled_at` datetime DEFAULT NULL,
  `cancellation_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `attended_at` datetime DEFAULT NULL,
  `arrived_at` datetime DEFAULT NULL,
  `completed_by` int DEFAULT NULL COMMENT 'Trainer yang mark complete',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_pt_booking_branch` (`branch_id`),
  KEY `idx_pt_booking_date` (`booking_date`),
  KEY `idx_pt_booking_trainer` (`trainer_id`,`booking_date`),
  KEY `pt_bookings_ibfk_1` (`member_pt_session_id`),
  KEY `pt_bookings_ibfk_2` (`user_id`),
  KEY `idx_pt_booking_session_status` (`member_pt_session_id`,`status`),
  KEY `idx_pt_booking_user_date` (`user_id`,`booking_date`),
  CONSTRAINT `pt_bookings_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `pt_bookings_ibfk_1` FOREIGN KEY (`member_pt_session_id`) REFERENCES `member_pt_sessions` (`id`),
  CONSTRAINT `pt_bookings_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `pt_bookings_ibfk_3` FOREIGN KEY (`trainer_id`) REFERENCES `trainers` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `pt_bookings`
--

LOCK TABLES `pt_bookings` WRITE;
/*!40000 ALTER TABLE `pt_bookings` DISABLE KEYS */;
INSERT INTO `pt_bookings` VALUES (1,1,1,22,5,'2026-12-21','15:00:00','16:00:00','attended',NULL,NULL,NULL,'2026-12-21 18:17:40',NULL,1,'2026-12-21 14:00:29','2026-12-21 18:17:40'),(2,1,1,22,5,'2026-12-24','07:00:00','08:00:00','booked',NULL,NULL,NULL,NULL,NULL,NULL,'2026-12-21 14:01:00',NULL);
/*!40000 ALTER TABLE `pt_bookings` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `pt_packages`
--

DROP TABLE IF EXISTS `pt_packages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `pt_packages` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `session_count` int NOT NULL COMMENT 'Jumlah session',
  `session_duration` int DEFAULT '60' COMMENT 'Durasi per session dalam menit',
  `price` decimal(12,2) NOT NULL,
  `valid_days` int DEFAULT '90' COMMENT 'Masa berlaku paket dalam hari',
  `trainer_id` int DEFAULT NULL COMMENT 'NULL = semua trainer',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `trainer_id` (`trainer_id`),
  CONSTRAINT `pt_packages_ibfk_1` FOREIGN KEY (`trainer_id`) REFERENCES `trainers` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `pt_packages`
--

LOCK TABLES `pt_packages` WRITE;
/*!40000 ALTER TABLE `pt_packages` DISABLE KEYS */;
INSERT INTO `pt_packages` VALUES (1,'PT 1 Session','Single personal training session',1,60,250000.00,30,NULL,1,'2026-01-29 13:19:04','2026-02-17 14:31:42'),(2,'PT 5 Sessions','5 personal training sessions',5,60,1100000.00,60,NULL,1,'2026-01-29 13:19:04',NULL),(3,'PT 10 Sessions','10 personal training sessions',10,60,2000000.00,90,NULL,1,'2026-01-29 13:19:04',NULL),(4,'PT 20 Sessions','20 personal training sessions',20,60,3500000.00,120,NULL,1,'2026-01-29 13:19:04',NULL);
/*!40000 ALTER TABLE `pt_packages` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `quota_adjustments`
--

DROP TABLE IF EXISTS `quota_adjustments`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `quota_adjustments` (
  `id` int NOT NULL AUTO_INCREMENT,
  `kind` enum('pt','class_pass','membership') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `entitlement_id` int NOT NULL,
  `user_id` int NOT NULL,
  `delta` int NOT NULL,
  `remaining_before` int NOT NULL,
  `remaining_after` int NOT NULL,
  `extend_days` int NOT NULL DEFAULT '0',
  `expire_before` date DEFAULT NULL,
  `expire_after` date DEFAULT NULL,
  `reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `created_by` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_quota_adj_entitlement` (`kind`,`entitlement_id`),
  KEY `idx_quota_adj_user` (`user_id`),
  KEY `quota_adjustments_actor_fk` (`created_by`),
  CONSTRAINT `quota_adjustments_actor_fk` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `quota_adjustments_user_fk` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `quota_adjustments`
--

LOCK TABLES `quota_adjustments` WRITE;
/*!40000 ALTER TABLE `quota_adjustments` DISABLE KEYS */;
/*!40000 ALTER TABLE `quota_adjustments` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `referrals`
--

DROP TABLE IF EXISTS `referrals`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `referrals` (
  `id` int NOT NULL AUTO_INCREMENT,
  `referrer_id` int NOT NULL,
  `referee_id` int NOT NULL,
  `code` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `status` enum('pending','qualified','rewarded','void') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'pending',
  `transaction_id` int DEFAULT NULL,
  `qualified_at` datetime DEFAULT NULL,
  `release_at` datetime DEFAULT NULL,
  `rewarded_at` datetime DEFAULT NULL,
  `referrer_points` int NOT NULL DEFAULT '0',
  `referee_points` int NOT NULL DEFAULT '0',
  `void_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_referrals_referee` (`referee_id`),
  KEY `idx_referrals_referrer` (`referrer_id`,`status`),
  KEY `idx_referrals_release` (`status`,`release_at`),
  CONSTRAINT `referrals_referee_fk` FOREIGN KEY (`referee_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `referrals_referrer_fk` FOREIGN KEY (`referrer_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `referrals`
--

LOCK TABLES `referrals` WRITE;
/*!40000 ALTER TABLE `referrals` DISABLE KEYS */;
/*!40000 ALTER TABLE `referrals` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `role_permissions`
--

DROP TABLE IF EXISTS `role_permissions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `role_permissions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `role_id` int NOT NULL,
  `permission_id` int NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_role_permission` (`role_id`,`permission_id`),
  KEY `permission_id` (`permission_id`),
  CONSTRAINT `role_permissions_ibfk_1` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`) ON DELETE CASCADE,
  CONSTRAINT `role_permissions_ibfk_2` FOREIGN KEY (`permission_id`) REFERENCES `permissions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=177 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `role_permissions`
--

LOCK TABLES `role_permissions` WRITE;
/*!40000 ALTER TABLE `role_permissions` DISABLE KEYS */;
INSERT INTO `role_permissions` VALUES (1,1,1,'2026-01-29 13:19:04'),(2,1,2,'2026-01-29 13:19:04'),(3,1,3,'2026-01-29 13:19:04'),(4,1,4,'2026-01-29 13:19:04'),(5,1,5,'2026-01-29 13:19:04'),(6,1,6,'2026-01-29 13:19:04'),(7,1,7,'2026-01-29 13:19:04'),(8,1,8,'2026-01-29 13:19:04'),(9,1,9,'2026-01-29 13:19:04'),(10,1,10,'2026-01-29 13:19:04'),(11,1,11,'2026-01-29 13:19:04'),(12,1,12,'2026-01-29 13:19:04'),(13,1,13,'2026-01-29 13:19:04'),(14,1,14,'2026-01-29 13:19:04'),(15,1,15,'2026-01-29 13:19:04'),(16,1,16,'2026-01-29 13:19:04'),(17,1,17,'2026-01-29 13:19:04'),(18,1,18,'2026-01-29 13:19:04'),(19,1,19,'2026-01-29 13:19:04'),(20,1,20,'2026-01-29 13:19:04'),(21,1,21,'2026-01-29 13:19:04'),(22,1,22,'2026-01-29 13:19:04'),(23,1,23,'2026-01-29 13:19:04'),(24,1,24,'2026-01-29 13:19:04'),(25,1,25,'2026-01-29 13:19:04'),(26,1,26,'2026-01-29 13:19:04'),(27,1,27,'2026-01-29 13:19:04'),(28,1,28,'2026-01-29 13:19:04'),(29,1,29,'2026-01-29 13:19:04'),(30,1,30,'2026-01-29 13:19:04'),(31,1,31,'2026-01-29 13:19:04'),(32,1,32,'2026-01-29 13:19:04'),(33,1,33,'2026-01-29 13:19:04'),(34,1,34,'2026-01-29 13:19:04'),(35,1,35,'2026-01-29 13:19:04'),(36,1,36,'2026-01-29 13:19:04'),(37,1,37,'2026-01-29 13:19:04'),(38,1,38,'2026-01-29 13:19:04'),(39,1,39,'2026-01-29 13:19:04'),(40,1,40,'2026-01-29 13:19:04'),(41,1,41,'2026-01-29 13:19:04'),(42,1,42,'2026-01-29 13:19:04'),(43,1,43,'2026-01-29 13:19:04'),(44,1,44,'2026-01-29 13:19:04'),(45,1,45,'2026-01-29 13:19:04'),(46,1,46,'2026-01-29 13:19:04'),(47,1,47,'2026-01-29 13:19:04'),(48,1,48,'2026-01-29 13:19:04'),(49,1,49,'2026-01-29 13:19:04'),(50,2,1,'2026-01-29 13:19:04'),(51,2,2,'2026-01-29 13:19:04'),(52,2,3,'2026-01-29 13:19:04'),(53,2,4,'2026-01-29 13:19:04'),(56,2,13,'2026-01-29 13:19:04'),(57,2,14,'2026-01-29 13:19:04'),(58,2,15,'2026-01-29 13:19:04'),(59,2,16,'2026-01-29 13:19:04'),(60,2,17,'2026-01-29 13:19:04'),(61,2,18,'2026-01-29 13:19:04'),(62,2,19,'2026-01-29 13:19:04'),(63,2,20,'2026-01-29 13:19:04'),(64,2,21,'2026-01-29 13:19:04'),(65,2,22,'2026-01-29 13:19:04'),(66,2,23,'2026-01-29 13:19:04'),(67,2,24,'2026-01-29 13:19:04'),(68,2,25,'2026-01-29 13:19:04'),(69,2,26,'2026-01-29 13:19:04'),(70,2,27,'2026-01-29 13:19:04'),(71,2,28,'2026-01-29 13:19:04'),(72,2,29,'2026-01-29 13:19:04'),(73,2,30,'2026-01-29 13:19:04'),(74,2,31,'2026-01-29 13:19:04'),(75,2,32,'2026-01-29 13:19:04'),(76,2,33,'2026-01-29 13:19:04'),(77,2,34,'2026-01-29 13:19:04'),(78,2,35,'2026-01-29 13:19:04'),(79,2,36,'2026-01-29 13:19:04'),(80,2,37,'2026-01-29 13:19:04'),(81,2,38,'2026-01-29 13:19:04'),(82,2,39,'2026-01-29 13:19:04'),(83,2,40,'2026-01-29 13:19:04'),(84,2,41,'2026-01-29 13:19:04'),(85,2,42,'2026-01-29 13:19:04'),(86,2,43,'2026-01-29 13:19:04'),(89,2,46,'2026-01-29 13:19:04'),(91,3,17,'2026-01-29 13:19:04'),(93,3,46,'2026-01-29 13:19:04'),(100,4,46,'2026-01-29 13:19:04'),(101,5,1,'2026-01-29 13:19:04'),(102,5,13,'2026-01-29 13:19:04'),(103,5,14,'2026-01-29 13:19:04'),(104,5,17,'2026-01-29 13:19:04'),(105,5,21,'2026-01-29 13:19:04'),(106,5,25,'2026-01-29 13:19:04'),(107,5,29,'2026-01-29 13:19:04'),(108,5,30,'2026-01-29 13:19:04'),(109,5,33,'2026-01-29 13:19:04'),(110,5,37,'2026-01-29 13:19:04'),(111,5,38,'2026-01-29 13:19:04'),(112,5,40,'2026-01-29 13:19:04'),(113,5,46,'2026-01-29 13:19:04'),(114,1,51,'2026-02-04 15:21:46'),(115,1,53,'2026-02-04 15:21:46'),(116,1,52,'2026-02-04 15:21:46'),(117,1,50,'2026-02-04 15:21:46'),(121,2,51,'2026-02-04 15:21:46'),(122,2,53,'2026-02-04 15:21:46'),(123,2,52,'2026-02-04 15:21:46'),(124,2,50,'2026-02-04 15:21:46'),(125,2,54,'2026-12-19 15:35:18'),(126,5,54,'2026-12-19 15:35:18'),(127,1,54,'2026-12-19 15:35:18'),(132,1,58,'2026-12-20 21:41:30'),(133,2,58,'2026-12-20 21:41:30'),(134,1,59,'2026-12-20 21:41:30'),(135,2,59,'2026-12-20 21:41:30'),(136,1,57,'2026-12-20 21:41:30'),(137,2,57,'2026-12-20 21:41:30'),(139,5,58,'2026-12-20 21:41:30'),(140,5,57,'2026-12-20 21:41:30'),(144,2,63,'2026-12-21 10:23:46'),(145,5,63,'2026-12-21 10:23:46'),(146,1,63,'2026-12-21 10:23:46'),(148,2,65,'2026-12-21 10:29:08'),(149,5,65,'2026-12-21 10:29:08'),(150,1,65,'2026-12-21 10:29:08'),(154,2,67,'2026-12-21 16:33:35'),(155,1,67,'2026-12-21 16:33:35'),(158,2,69,'2026-12-21 17:17:55'),(159,1,69,'2026-12-21 17:17:55'),(162,2,71,'2026-12-22 02:51:13'),(163,1,71,'2026-12-22 02:51:13'),(165,1,73,'2026-12-22 04:16:27'),(166,2,73,'2026-12-22 04:16:27'),(167,1,74,'2026-12-22 04:16:27'),(168,2,74,'2026-12-22 04:16:27'),(169,1,72,'2026-12-22 04:16:27'),(170,2,72,'2026-12-22 04:16:27'),(172,5,74,'2026-12-22 04:16:27');
/*!40000 ALTER TABLE `role_permissions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `roles`
--

DROP TABLE IF EXISTS `roles`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `roles` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=9 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `roles`
--

LOCK TABLES `roles` WRITE;
/*!40000 ALTER TABLE `roles` DISABLE KEYS */;
INSERT INTO `roles` VALUES (1,'superadmin','Super Administrator dengan akses penuh',1,'2026-01-29 13:19:04',NULL),(2,'admin','Administrator gym',1,'2026-01-29 13:19:04',NULL),(3,'member','Member gym',1,'2026-01-29 13:19:04',NULL),(4,'trainer','Personal trainer',1,'2026-01-29 13:19:04',NULL),(5,'staff','Staff kasir/front desk',1,'2026-01-29 13:19:04',NULL);
/*!40000 ALTER TABLE `roles` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `scheduler_runs`
--

DROP TABLE IF EXISTS `scheduler_runs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `scheduler_runs` (
  `job_key` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `last_run_at` datetime NOT NULL,
  PRIMARY KEY (`job_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `scheduler_runs`
--

LOCK TABLES `scheduler_runs` WRITE;
/*!40000 ALTER TABLE `scheduler_runs` DISABLE KEYS */;
INSERT INTO `scheduler_runs` VALUES ('auto_attend','2026-12-22 09:40:00'),('auto_checkout','2026-12-22 00:01:00'),('auto_no_show','2026-12-22 00:05:00'),('auto_unfreeze','2026-12-22 00:10:00'),('expire_class_waitlist','2026-12-22 00:07:00'),('expire_memberships','2026-12-22 00:15:00'),('expire_pending_transactions','2026-12-22 08:50:00'),('expiry_reminders','2026-12-22 08:16:55'),('points_expiry_reminders','2026-12-22 08:16:55'),('promote_waitlists','2026-12-22 09:42:00'),('purge_audit_logs','2026-12-22 02:25:11'),('upcoming_reminders','2026-12-22 09:40:00');
/*!40000 ALTER TABLE `scheduler_runs` ENABLE KEYS */;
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
) ENGINE=InnoDB AUTO_INCREMENT=47 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `settings`
--

LOCK TABLES `settings` WRITE;
/*!40000 ALTER TABLE `settings` DISABLE KEYS */;
INSERT INTO `settings` VALUES (1,'gym_name','Prime Fit','string','Nama gym','2026-01-29 13:19:05','2026-12-21 14:21:02'),(2,'gym_address','Jl. Contoh No. 123, Jakarta','string','Alamat gym','2026-01-29 13:19:05',NULL),(3,'gym_phone','021-1234567','string','Nomor telepon gym','2026-01-29 13:19:05',NULL),(4,'gym_email','info@moolaigym.com','string','Email gym','2026-01-29 13:19:05',NULL),(5,'tax_enabled','true','boolean','Aktifkan pajak','2026-01-29 13:19:05','2026-02-08 23:21:51'),(6,'tax_name','PPN','string','Nama pajak','2026-01-29 13:19:05',NULL),(7,'tax_percentage','11','number','Persentase pajak','2026-01-29 13:19:05',NULL),(8,'service_charge_enabled','true','boolean','Aktifkan service charge','2026-01-29 13:19:05','2026-02-08 23:10:05'),(9,'service_charge_percentage','5','number','Persentase service charge','2026-01-29 13:19:05',NULL),(10,'checkin_cooldown_minutes','1','number','Jeda minimal antar check-in (menit)','2026-01-29 13:19:05','2026-12-21 06:05:38'),(11,'class_booking_advance_days','7','number','Booking kelas maksimal H-berapa','2026-01-29 13:19:05',NULL),(12,'class_cancel_hours','1','number','Minimal jam sebelum kelas untuk cancel','2026-01-29 13:19:05','2026-02-11 18:11:12'),(13,'pt_booking_advance_days','14','number','Booking PT maksimal H-berapa','2026-01-29 13:19:05',NULL),(14,'pt_cancel_hours','2','number','Minimal jam sebelum PT untuk cancel','2026-01-29 13:19:05','2026-02-12 18:20:34'),(15,'subscription_retry_days','3','number','Berapa hari retry jika pembayaran gagal','2026-01-29 13:19:05',NULL),(16,'subscription_retry_count','3','number','Berapa kali retry pembayaran','2026-01-29 13:19:05',NULL),(17,'class_checkin_before_minutes','30','number','Boleh check-in kelas berapa menit sebelum mulai (0 = sepanjang hari)','2026-02-16 10:19:22','2026-12-21 00:07:25'),(18,'pt_checkin_before_minutes','30','number','Boleh check-in PT berapa menit sebelum mulai (0 = sepanjang hari)','2026-02-16 10:38:28','2026-12-21 00:07:25'),(20,'max_freeze_days','30','number','Maksimal total hari freeze per membership (kumulatif, 0 = tanpa batas)','2026-12-20 23:14:59',NULL),(21,'face_match_threshold','0.40','number','Ambang kemiripan wajah untuk kiosk (cosine SFace, 0-1)','2026-12-21 00:56:35',NULL),(22,'face_cctv_threshold','0.45','number','Ambang kemiripan wajah untuk CCTV (cosine SFace, 0-1)','2026-12-21 00:56:35',NULL),(23,'face_gallery_version','2','number','Versi galeri wajah (naik setiap daftar/hapus wajah, untuk invalidasi cache)','2026-12-21 00:56:35','2026-12-21 01:42:07'),(24,'legal_terms_html','<h1>Syarat &amp; Ketentuan Keanggotaan Prime Fit</h1>\n<p>Syarat &amp; Ketentuan ini (selanjutnya disebut <b>&quot;Ketentuan&quot;</b>) merupakan perjanjian yang sah dan mengikat antara pengelola Prime Fit (selanjutnya disebut <b>&quot;Pengelola&quot;</b>) dengan setiap orang yang mendaftar, membeli layanan, dan/atau menggunakan aplikasi maupun fasilitas Prime Fit (selanjutnya disebut <b>&quot;Anggota&quot;</b>).</p>\n<p>Dengan mencentang kotak persetujuan pada saat pendaftaran, membeli paket, atau menggunakan fasilitas, Anggota menyatakan telah membaca, memahami, dan menyetujui seluruh isi Ketentuan ini. Apabila Anggota tidak menyetujui sebagian atau seluruh Ketentuan, Anggota diminta untuk tidak melanjutkan pendaftaran maupun penggunaan layanan.</p>\n\n<h2>Pasal 1 &mdash; Definisi</h2>\n<p>Dalam Ketentuan ini, istilah-istilah berikut memiliki arti sebagai berikut:</p>\n<ol>\n<li><b>Aplikasi</b> adalah aplikasi seluler Prime Fit beserta seluruh fitur dan layanan di dalamnya.</li>\n<li><b>Akun</b> adalah akun pribadi Anggota yang terdaftar di Aplikasi menggunakan alamat email yang telah diverifikasi.</li>\n<li><b>Fasilitas</b> adalah area latihan, peralatan, ruang kelas, ruang ganti, loker, dan seluruh sarana lain di setiap cabang Prime Fit.</li>\n<li><b>Membership</b> adalah hak akses Anggota untuk menggunakan Fasilitas selama masa berlaku atau kuota kunjungan tertentu.</li>\n<li><b>Paket Kelas</b> adalah paket berisi sejumlah kredit untuk mengikuti kelas kelompok sesuai jadwal.</li>\n<li><b>Paket Personal Trainer (PT)</b> adalah paket berisi sejumlah sesi latihan bersama trainer yang ditunjuk.</li>\n<li><b>Transaksi</b> adalah setiap pembelian produk, Membership, Paket Kelas, Paket PT, atau layanan lain, baik melalui Aplikasi maupun di kasir.</li>\n<li><b>Check-in</b> adalah pencatatan kehadiran Anggota di cabang melalui kode QR, pengenalan wajah, kamera CCTV, atau kasir.</li>\n</ol>\n\n<h2>Pasal 2 &mdash; Pendaftaran dan Akun</h2>\n<ol>\n<li>Calon Anggota wajib berusia minimal 17 (tujuh belas) tahun. Calon Anggota di bawah usia tersebut hanya dapat mendaftar dengan persetujuan dan pendampingan orang tua atau wali.</li>\n<li>Anggota wajib memberikan data yang benar, lengkap, dan terkini, termasuk nama, alamat email, dan nomor telepon, serta memperbaruinya apabila terjadi perubahan.</li>\n<li>Satu Akun hanya untuk satu orang. Akun, Membership, dan paket bersifat pribadi serta tidak dapat dipinjamkan, dijual, atau dialihkan kepada pihak lain.</li>\n<li>Anggota bertanggung jawab penuh atas kerahasiaan password, kode OTP, dan PIN, serta atas seluruh aktivitas yang dilakukan melalui Akunnya.</li>\n<li>Anggota wajib segera memberi tahu Pengelola apabila mengetahui atau menduga adanya penggunaan Akun tanpa izin.</li>\n<li>Pengelola berhak menolak pendaftaran, menangguhkan, atau menutup Akun yang terbukti menggunakan data palsu atau melanggar Ketentuan ini.</li>\n</ol>\n\n<h2>Pasal 3 &mdash; Membership</h2>\n<ol>\n<li>Membership berlaku sejak tanggal aktivasi sampai tanggal berakhir atau sampai kuota kunjungan habis, sesuai jenis Membership yang dibeli.</li>\n<li>Apabila Anggota membeli Membership baru saat Membership sebelumnya masih aktif, Membership baru dimulai setelah Membership sebelumnya berakhir.</li>\n<li>Membership hanya dapat dibekukan (freeze) sesuai batas maksimal hari yang ditetapkan Pengelola dan diajukan sebelum masa freeze dimulai.</li>\n<li>Masa berlaku yang tidak digunakan, termasuk karena Anggota tidak datang, tidak dapat diperpanjang, diuangkan, atau dialihkan, kecuali ditentukan lain oleh Pengelola.</li>\n<li>Apabila tersedia fitur perpanjangan otomatis, Anggota dapat mengaktifkan atau menonaktifkannya melalui Aplikasi sebelum Membership berakhir.</li>\n</ol>\n\n<h2>Pasal 4 &mdash; Paket Kelas dan Paket Personal Trainer</h2>\n<ol>\n<li>Kredit Paket Kelas dan sesi Paket PT berlaku sampai tanggal kedaluwarsa yang tertera di Aplikasi. Kredit atau sesi yang tidak digunakan sampai tanggal tersebut dinyatakan hangus.</li>\n<li>Booking kelas dibuka paling cepat sesuai batas hari yang ditetapkan di Aplikasi dan bergantung pada ketersediaan kuota peserta.</li>\n<li>Pembatalan booking kelas atau sesi PT hanya dapat dilakukan paling lambat sesuai batas jam sebelum jadwal dimulai sebagaimana tertera di Aplikasi. Pembatalan yang melewati batas tersebut atau ketidakhadiran tanpa pembatalan (no-show) dianggap sebagai sesi terpakai.</li>\n<li>Paket PT berlaku untuk trainer yang dipilih saat pembelian. Penggantian trainer hanya dapat dilakukan atas persetujuan Pengelola.</li>\n<li>Pengelola berhak mengubah jadwal, ruangan, instruktur, atau membatalkan kelas karena alasan operasional. Dalam hal kelas dibatalkan oleh Pengelola, kredit Anggota akan dikembalikan.</li>\n</ol>\n\n<h2>Pasal 5 &mdash; Harga, Pembayaran, dan Batas Waktu</h2>\n<ol>\n<li>Harga yang berlaku adalah harga yang tercantum di Aplikasi atau di kasir pada saat Transaksi dibuat, termasuk pajak dan biaya layanan yang ditampilkan dalam ringkasan pembayaran.</li>\n<li>Pembayaran dapat dilakukan melalui metode yang tersedia, antara lain tunai di kasir, transfer, QRIS, kartu, atau dompet digital.</li>\n<li>Transaksi yang dibuat melalui Aplikasi wajib dibayar dan dikonfirmasi dalam batas waktu yang ditampilkan. Transaksi yang tidak dibayar sampai batas waktu tersebut akan dibatalkan secara otomatis.</li>\n<li>Untuk pembayaran non-tunai, Anggota wajib mengunggah bukti pembayaran yang sah. Layanan baru aktif setelah pembayaran diverifikasi oleh Pengelola.</li>\n<li>Pengelola berhak menolak Transaksi apabila bukti pembayaran tidak valid, tidak sesuai nominal, atau diduga palsu.</li>\n<li>Invoice setiap Transaksi dapat diunduh melalui Aplikasi dan merupakan bukti Transaksi yang sah.</li>\n</ol>\n\n<h2>Pasal 6 &mdash; Promo dan Voucher</h2>\n<ol>\n<li>Promo dan voucher berlaku sesuai syarat masing-masing, antara lain periode berlaku, minimum pembelian, jenis item, batas penggunaan, dan ketentuan khusus member.</li>\n<li>Promo atau voucher yang dinyatakan tidak dapat digabung tidak dapat digunakan bersama promo atau voucher lain pada item yang sama.</li>\n<li>Promo dan voucher tidak dapat diuangkan, ditukar, atau dialihkan kepada pihak lain.</li>\n<li>Pengelola berhak membatalkan potongan harga yang diperoleh melalui penyalahgunaan, kecurangan, atau pelanggaran syarat promo.</li>\n</ol>\n\n<h2>Pasal 7 &mdash; Pengembalian Dana (Refund)</h2>\n<ol>\n<li>Pada prinsipnya, pembayaran yang telah diterima tidak dapat dikembalikan, kecuali dalam keadaan tertentu yang disetujui Pengelola, misalnya kesalahan transaksi atau layanan yang tidak dapat diberikan oleh Pengelola.</li>\n<li>Nominal refund dihitung secara proporsional berdasarkan pemakaian, antara lain sisa masa Membership, kredit kelas yang belum terpakai, atau sesi PT yang belum digunakan.</li>\n<li>Produk yang telah dibuka, dikonsumsi, atau rusak karena pemakaian tidak dapat dikembalikan.</li>\n<li>Dengan diprosesnya refund, layanan terkait dari Transaksi tersebut beserta booking yang akan datang dibatalkan, dan kuota promo atau voucher yang digunakan dipulihkan.</li>\n<li>Refund hanya dapat diproses oleh Pengelola yang berwenang dan dikembalikan melalui metode yang disepakati.</li>\n</ol>\n\n<h2>Pasal 8 &mdash; Check-in dan Akses Cabang</h2>\n<ol>\n<li>Setiap kunjungan wajib melakukan Check-in melalui metode yang tersedia di cabang. Pengelola berhak menolak akses Anggota yang tidak memiliki Membership atau paket aktif.</li>\n<li>Kode QR Check-in bersifat pribadi dan tidak boleh dibagikan. Penyalahgunaan kode QR milik Anggota lain merupakan pelanggaran berat.</li>\n<li>Anggota yang mendaftarkan data wajah menyetujui penggunaannya untuk Check-in otomatis melalui perangkat atau kamera CCTV di cabang.</li>\n<li>Akses ke cabang lain mengikuti jenis Membership dan ketentuan cabang masing-masing.</li>\n<li>Anggota wajib mematuhi jam operasional cabang yang ditetapkan Pengelola.</li>\n</ol>\n\n<h2>Pasal 9 &mdash; Tata Tertib Penggunaan Fasilitas</h2>\n<ol>\n<li>Anggota wajib mengenakan pakaian dan alas kaki olahraga yang sopan, bersih, dan aman.</li>\n<li>Anggota wajib menggunakan peralatan sesuai petunjuk, mengembalikan peralatan ke tempatnya, dan membersihkan peralatan setelah digunakan.</li>\n<li>Anggota dilarang membawa senjata, minuman beralkohol, obat-obatan terlarang, atau barang berbahaya ke area cabang.</li>\n<li>Anggota dilarang merokok, termasuk rokok elektrik, di seluruh area dalam cabang.</li>\n<li>Anggota wajib menjaga ketertiban, kebersihan, dan sikap saling menghormati, serta dilarang melakukan pelecehan, intimidasi, atau tindakan yang mengganggu Anggota lain.</li>\n<li>Pengambilan foto atau video yang menampilkan Anggota lain tanpa izin yang bersangkutan dilarang.</li>\n<li>Anggota bertanggung jawab atas kerusakan Fasilitas yang disebabkan oleh kelalaian atau kesengajaannya dan wajib mengganti kerugian tersebut.</li>\n<li>Kegiatan pelatihan berbayar oleh pihak di luar trainer resmi Prime Fit tidak diperbolehkan tanpa izin tertulis Pengelola.</li>\n</ol>\n\n<h2>Pasal 10 &mdash; Perlindungan Data Pribadi</h2>\n<ol>\n<li>Pengelola mengumpulkan dan memproses data pribadi Anggota, antara lain identitas, kontak, riwayat Transaksi, riwayat Check-in, data kesehatan yang diisi secara sukarela, serta data wajah apabila Anggota mendaftarkannya.</li>\n<li>Data pribadi digunakan untuk menyelenggarakan layanan, memproses Transaksi, mencatat kehadiran, menjaga keamanan, mengirim notifikasi layanan, dan meningkatkan kualitas layanan.</li>\n<li>Pengelola tidak menjual data pribadi Anggota dan tidak membagikannya kepada pihak ketiga tanpa persetujuan Anggota, kecuali kepada mitra pemrosesan yang membantu penyelenggaraan layanan atau apabila diwajibkan oleh peraturan perundang-undangan.</li>\n<li>Pengelola menerapkan langkah keamanan yang wajar untuk melindungi data pribadi dari akses, perubahan, atau pengungkapan tanpa izin.</li>\n<li>Anggota berhak mengakses, memperbarui, dan meminta penghapusan data pribadi tertentu, termasuk data wajah, melalui Aplikasi atau dengan menghubungi Pengelola, sepanjang tidak bertentangan dengan kewajiban penyimpanan data menurut peraturan yang berlaku.</li>\n</ol>\n\n<h2>Pasal 11 &mdash; Komunikasi dan Notifikasi</h2>\n<ol>\n<li>Anggota menyetujui menerima pemberitahuan terkait layanan melalui Aplikasi, email, atau nomor telepon yang terdaftar, antara lain status pembayaran, pengingat jadwal, dan perubahan layanan.</li>\n<li>Pemberitahuan yang dikirim ke alamat email atau ke Aplikasi Anggota dianggap telah diterima oleh Anggota.</li>\n</ol>\n\n<h2>Pasal 12 &mdash; Penangguhan dan Pengakhiran</h2>\n<ol>\n<li>Pengelola berhak memberikan teguran, menangguhkan akses, atau mengakhiri keanggotaan Anggota yang melanggar Ketentuan ini, tata tertib cabang, atau peraturan perundang-undangan.</li>\n<li>Dalam hal keanggotaan diakhiri karena pelanggaran berat, sisa masa Membership atau paket tidak dapat dikembalikan.</li>\n<li>Anggota dapat mengakhiri keanggotaan dengan menghubungi Pengelola. Pengakhiran atas permintaan Anggota tidak dengan sendirinya menimbulkan hak atas refund, kecuali sesuai Pasal 7.</li>\n</ol>\n\n<h2>Pasal 13 &mdash; Keadaan Kahar (Force Majeure)</h2>\n<p>Pengelola tidak bertanggung jawab atas kegagalan atau keterlambatan pemberian layanan yang disebabkan oleh keadaan di luar kendali yang wajar, antara lain bencana alam, kebakaran, banjir, wabah penyakit, kebijakan pemerintah, gangguan listrik atau jaringan, kerusuhan, dan keadaan serupa. Dalam keadaan tersebut, Pengelola akan berupaya memberikan kompensasi yang wajar, misalnya perpanjangan masa berlaku.</p>\n\n<h2>Pasal 14 &mdash; Perubahan Ketentuan</h2>\n<ol>\n<li>Pengelola dapat mengubah Ketentuan ini sewaktu-waktu. Versi terbaru beserta tanggal berlakunya selalu dapat dilihat dan diunduh melalui menu Profil di Aplikasi.</li>\n<li>Penggunaan layanan setelah tanggal berlakunya perubahan dianggap sebagai persetujuan Anggota atas Ketentuan yang telah diubah.</li>\n</ol>\n\n<h2>Pasal 15 &mdash; Hukum yang Berlaku dan Penyelesaian Sengketa</h2>\n<ol>\n<li>Ketentuan ini diatur dan ditafsirkan berdasarkan hukum Negara Republik Indonesia.</li>\n<li>Setiap perselisihan yang timbul akan diselesaikan terlebih dahulu secara musyawarah untuk mufakat dalam waktu 30 (tiga puluh) hari sejak perselisihan diberitahukan.</li>\n<li>Apabila musyawarah tidak mencapai kesepakatan, para pihak sepakat menyelesaikan perselisihan melalui pengadilan negeri di wilayah cabang tempat Anggota terdaftar.</li>\n</ol>\n\n<h2>Pasal 16 &mdash; Ketentuan Lain</h2>\n<ol>\n<li>Apabila terdapat ketentuan yang dinyatakan tidak sah atau tidak dapat dilaksanakan, ketentuan lainnya tetap berlaku sepenuhnya.</li>\n<li>Ketentuan ini merupakan satu kesatuan dengan Disclaimer dan Pernyataan Risiko, tata tertib cabang, serta syarat khusus promo yang berlaku.</li>\n<li>Pertanyaan, keluhan, atau permintaan terkait Ketentuan ini dapat disampaikan melalui kasir cabang atau kontak resmi yang tercantum di Aplikasi.</li>\n</ol>\n\n<hr>\n<h3>Pernyataan Persetujuan</h3>\n<p>Dengan mencentang kotak persetujuan pada Aplikasi, Anggota menyatakan telah membaca, memahami, dan menyetujui seluruh isi Syarat &amp; Ketentuan ini secara sadar dan tanpa paksaan, serta tunduk pada setiap perubahannya di kemudian hari.</p>','string','Syarat & Ketentuan (HTML) √¢‚Ç¨‚Äù ditampilkan saat registrasi & di profil member','2026-12-21 14:20:21','2026-12-21 14:29:04'),(25,'legal_disclaimer_html','<h1>Disclaimer dan Pernyataan Penerimaan Risiko</h1>\n<p>Dokumen ini (selanjutnya disebut <b>&quot;Pernyataan&quot;</b>) merupakan bagian yang tidak terpisahkan dari Syarat &amp; Ketentuan Keanggotaan Prime Fit. Pernyataan ini wajib dibaca dengan saksama oleh setiap Anggota sebelum menggunakan Fasilitas, mengikuti kelas, atau berlatih bersama Personal Trainer.</p>\n<p>Aktivitas kebugaran dan olahraga pada dasarnya mengandung risiko. Dengan mencentang kotak persetujuan, Anggota menyatakan memahami risiko tersebut dan menerima seluruh isi Pernyataan ini.</p>\n\n<h2>Pasal 1 &mdash; Pernyataan Kondisi Kesehatan</h2>\n<ol>\n<li>Anggota menyatakan berada dalam kondisi sehat jasmani dan rohani serta layak melakukan aktivitas fisik, termasuk latihan beban, kardio, dan kelas kelompok.</li>\n<li>Anggota menyatakan tidak mengetahui adanya kondisi medis yang dapat membahayakan dirinya apabila melakukan aktivitas fisik, atau telah memperoleh izin dari dokter untuk berolahraga.</li>\n<li>Anggota yang memiliki atau pernah memiliki kondisi berikut wajib berkonsultasi dengan dokter sebelum berlatih dan memberi tahu trainer atau staf:\n<ul>\n<li>penyakit jantung, nyeri dada, atau tekanan darah tinggi maupun rendah;</li>\n<li>diabetes, asma, epilepsi, atau gangguan pernapasan;</li>\n<li>cedera atau gangguan tulang, sendi, otot, dan tulang belakang;</li>\n<li>riwayat operasi dalam 12 (dua belas) bulan terakhir;</li>\n<li>sedang hamil atau dalam masa pemulihan setelah melahirkan;</li>\n<li>kondisi medis lain atau sedang mengonsumsi obat yang memengaruhi kemampuan fisik.</li>\n</ul>\n</li>\n<li>Anggota bertanggung jawab memperbarui informasi kesehatan di Aplikasi atau kepada staf apabila terjadi perubahan kondisi kesehatan.</li>\n</ol>\n\n<h2>Pasal 2 &mdash; Risiko Aktivitas Latihan</h2>\n<ol>\n<li>Anggota memahami bahwa aktivitas latihan dapat menimbulkan risiko, antara lain kelelahan, kram, keseleo, nyeri otot, cedera sendi atau tulang, pingsan, gangguan jantung, dan dalam keadaan sangat jarang dapat berakibat fatal.</li>\n<li>Risiko tersebut dapat timbul dari intensitas latihan yang berlebihan, teknik yang tidak tepat, kondisi tubuh Anggota, maupun interaksi dengan Anggota lain di area latihan.</li>\n<li>Anggota secara sadar dan sukarela memilih untuk berpartisipasi dalam aktivitas latihan serta menerima risiko yang melekat pada aktivitas tersebut.</li>\n</ol>\n\n<h2>Pasal 3 &mdash; Kewajiban Anggota Saat Berlatih</h2>\n<ol>\n<li>Melakukan pemanasan sebelum dan pendinginan setelah berlatih.</li>\n<li>Berlatih sesuai kemampuan dan tidak memaksakan diri melampaui batas fisik.</li>\n<li>Menggunakan peralatan sesuai petunjuk penggunaan dan meminta bantuan staf atau trainer apabila belum memahami cara penggunaannya.</li>\n<li>Menggunakan pendamping (spotter) untuk latihan beban berat.</li>\n<li>Segera menghentikan latihan dan memberi tahu staf apabila mengalami pusing, mual, nyeri dada, sesak napas, jantung berdebar tidak wajar, atau rasa tidak nyaman lainnya.</li>\n<li>Memastikan kecukupan cairan tubuh dan tidak berlatih dalam keadaan sakit, sangat lelah, atau di bawah pengaruh alkohol maupun obat-obatan.</li>\n</ol>\n\n<h2>Pasal 4 &mdash; Program Latihan dan Saran Trainer</h2>\n<ol>\n<li>Program latihan, saran nutrisi, dan arahan dari trainer atau instruktur bersifat umum untuk tujuan kebugaran dan bukan merupakan diagnosis, terapi, atau nasihat medis.</li>\n<li>Hasil latihan, seperti penurunan berat badan atau peningkatan massa otot, berbeda pada setiap orang dan tidak dijamin oleh Pengelola maupun trainer.</li>\n<li>Anggota wajib menginformasikan kondisi kesehatan dan cedera kepada trainer agar program dapat disesuaikan. Pengelola tidak bertanggung jawab atas akibat yang timbul dari informasi yang tidak disampaikan.</li>\n</ol>\n\n<h2>Pasal 5 &mdash; Pembatasan Tanggung Jawab</h2>\n<ol>\n<li>Sepanjang diizinkan oleh peraturan perundang-undangan, Pengelola, staf, dan trainer tidak bertanggung jawab atas cedera, sakit, atau kerugian yang timbul akibat:\n<ul>\n<li>kelalaian atau kesalahan Anggota sendiri;</li>\n<li>penggunaan peralatan yang tidak sesuai petunjuk;</li>\n<li>pelanggaran tata tertib cabang atau arahan staf;</li>\n<li>kondisi kesehatan Anggota yang tidak diinformasikan;</li>\n<li>tindakan Anggota lain atau pihak ketiga.</li>\n</ul>\n</li>\n<li>Ketentuan pada ayat 1 tidak menghapus tanggung jawab Pengelola atas kerugian yang terbukti disebabkan oleh kelalaian berat atau kesengajaan Pengelola.</li>\n</ol>\n\n<h2>Pasal 6 &mdash; Pertolongan Pertama dan Tindakan Darurat</h2>\n<ol>\n<li>Dalam keadaan darurat, Anggota memberikan izin kepada staf untuk memberikan pertolongan pertama dan menghubungi layanan medis atau kontak darurat yang terdaftar di Aplikasi.</li>\n<li>Biaya perawatan medis, ambulans, dan rumah sakit yang timbul menjadi tanggung jawab Anggota.</li>\n<li>Anggota dianjurkan mengisi kontak darurat dan catatan kesehatan di menu Profil Aplikasi.</li>\n</ol>\n\n<h2>Pasal 7 &mdash; Barang Pribadi dan Loker</h2>\n<ol>\n<li>Anggota bertanggung jawab penuh atas barang pribadi yang dibawa ke cabang.</li>\n<li>Pengelola tidak bertanggung jawab atas kehilangan, pencurian, atau kerusakan barang pribadi, termasuk barang yang disimpan di loker.</li>\n<li>Anggota dianjurkan untuk tidak membawa barang berharga dan selalu mengunci loker yang digunakan.</li>\n<li>Barang yang tertinggal lebih dari 7 (tujuh) hari dapat diserahkan, disumbangkan, atau dimusnahkan oleh Pengelola.</li>\n</ol>\n\n<h2>Pasal 8 &mdash; Kamera Pengawas (CCTV) dan Dokumentasi</h2>\n<ol>\n<li>Area cabang diawasi kamera CCTV untuk keperluan keamanan, keselamatan, dan Check-in otomatis.</li>\n<li>Rekaman CCTV hanya digunakan untuk keperluan operasional dan keamanan, disimpan dalam jangka waktu terbatas, dan hanya dapat diakses oleh pihak yang berwenang atau atas permintaan aparat penegak hukum.</li>\n<li>Pengelola dapat melakukan dokumentasi kegiatan untuk keperluan informasi dan promosi. Anggota yang tidak bersedia tampil dalam dokumentasi tersebut dapat menyampaikannya kepada staf.</li>\n</ol>\n\n<h2>Pasal 9 &mdash; Anggota di Bawah Umur</h2>\n<p>Bagi Anggota yang belum berusia 17 (tujuh belas) tahun, orang tua atau wali yang memberikan persetujuan menyatakan turut memahami dan menerima seluruh isi Pernyataan ini, serta bertanggung jawab atas pengawasan Anggota selama berada di cabang.</p>\n\n<h2>Pasal 10 &mdash; Keberlakuan</h2>\n<ol>\n<li>Pernyataan ini berlaku sejak Anggota menyetujuinya dan tetap berlaku selama Anggota menggunakan layanan dan Fasilitas Prime Fit.</li>\n<li>Pengelola dapat memperbarui Pernyataan ini sewaktu-waktu. Versi terbaru selalu dapat dilihat dan diunduh melalui menu Profil di Aplikasi.</li>\n</ol>\n\n<hr>\n<h3>Pernyataan Anggota</h3>\n<p>Dengan mencentang kotak persetujuan pada Aplikasi, Anggota menyatakan bahwa:</p>\n<ol>\n<li>Anggota telah membaca dan memahami seluruh isi Pernyataan ini;</li>\n<li>informasi kesehatan yang diberikan adalah benar;</li>\n<li>Anggota berpartisipasi dalam aktivitas latihan atas kehendak sendiri dan menerima risiko yang melekat padanya; dan</li>\n<li>persetujuan ini diberikan secara sadar, sukarela, dan tanpa paksaan dari pihak mana pun.</li>\n</ol>','string','Disclaimer (HTML) √¢‚Ç¨‚Äù ditampilkan saat registrasi & di profil member','2026-12-21 14:20:21','2026-12-21 14:29:04'),(29,'points_enabled','true','boolean','Aktifkan program poin','2026-12-22 02:51:13',NULL),(30,'points_earn_percent','1','number','Poin didapat (% dari belanja bersih, 1 poin = Rp1)','2026-12-22 02:51:13',NULL),(31,'points_redeem_min','1000','number','Minimal poin sekali pakai','2026-12-22 02:51:13',NULL),(32,'points_redeem_max_percent','50','number','Maks. potongan poin (% dari total belanja)','2026-12-22 02:51:13',NULL),(33,'points_expiry_months','12','number','Masa berlaku poin (bulan, 0 = tidak hangus)','2026-12-22 02:51:13',NULL),(34,'referral_enabled','true','boolean','Aktifkan program referral','2026-12-22 02:51:13',NULL),(35,'referral_referrer_points','20000','number','Poin untuk member yang mengajak','2026-12-22 02:51:13',NULL),(36,'referral_referee_points','10000','number','Poin untuk member baru yang diajak','2026-12-22 02:51:13',NULL),(37,'referral_min_purchase','150000','number','Minimal pembelian pertama agar referral berlaku (Rp)','2026-12-22 02:51:13',NULL),(38,'referral_hold_days','7','number','Masa tahan hadiah referral (hari, batal jika di-refund)','2026-12-22 02:51:13',NULL),(39,'referral_monthly_cap','10','number','Maks. hadiah referral per pengajak per bulan (0 = tanpa batas)','2026-12-22 02:51:13',NULL),(40,'midtrans_server_key','SB-Mid-server-MFj0aErbzSAtzxU8NgAU7NyZ','string','Midtrans server key (rahasia)','2026-12-22 08:48:57','2026-12-22 08:56:00'),(41,'midtrans_client_key','SB-Mid-client-s5RkUiJF27nf95jH','string','Midtrans client key','2026-12-22 08:48:57','2026-12-22 08:56:00'),(42,'midtrans_is_production','false','boolean','Midtrans mode production (mati = sandbox)','2026-12-22 08:48:57',NULL);
/*!40000 ALTER TABLE `settings` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `subscription_invoices`
--

DROP TABLE IF EXISTS `subscription_invoices`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `subscription_invoices` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int DEFAULT NULL COMMENT 'Cabang yang generate invoice',
  `subscription_id` int NOT NULL,
  `transaction_id` int DEFAULT NULL COMMENT 'FK ke transactions jika sudah bayar',
  `invoice_number` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `amount` decimal(12,2) NOT NULL,
  `billing_period_start` date NOT NULL,
  `billing_period_end` date NOT NULL,
  `due_date` date NOT NULL,
  `status` enum('pending','paid','failed','cancelled') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'pending',
  `attempt_count` int DEFAULT '0',
  `last_attempt_at` datetime DEFAULT NULL,
  `paid_at` datetime DEFAULT NULL,
  `failed_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `invoice_number` (`invoice_number`),
  KEY `idx_sub_invoice_branch` (`branch_id`),
  KEY `idx_subscription_invoice` (`subscription_id`),
  KEY `idx_invoice_due_date` (`due_date`,`status`),
  KEY `subscription_invoices_ibfk_2` (`transaction_id`),
  CONSTRAINT `subscription_invoices_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL,
  CONSTRAINT `subscription_invoices_ibfk_1` FOREIGN KEY (`subscription_id`) REFERENCES `subscriptions` (`id`) ON DELETE CASCADE,
  CONSTRAINT `subscription_invoices_ibfk_2` FOREIGN KEY (`transaction_id`) REFERENCES `transactions` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `subscription_invoices`
--

LOCK TABLES `subscription_invoices` WRITE;
/*!40000 ALTER TABLE `subscription_invoices` DISABLE KEYS */;
/*!40000 ALTER TABLE `subscription_invoices` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `subscriptions`
--

DROP TABLE IF EXISTS `subscriptions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `subscriptions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `subscription_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `user_id` int NOT NULL,
  `item_type` enum('membership','class_pass','pt_package') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `item_id` int NOT NULL COMMENT 'FK ke packages',
  `item_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `base_price` decimal(12,2) NOT NULL,
  `discount_type` enum('percentage','fixed') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `discount_value` decimal(12,2) DEFAULT '0.00',
  `discount_amount` decimal(12,2) DEFAULT '0.00',
  `recurring_price` decimal(12,2) NOT NULL COMMENT 'Harga yang dicharge setiap cycle',
  `billing_cycle` enum('weekly','monthly','quarterly','yearly') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `billing_day` tinyint DEFAULT '1' COMMENT 'Tanggal billing (1-31)',
  `next_billing_date` date NOT NULL,
  `payment_method_id` int DEFAULT NULL,
  `status` enum('active','paused','cancelled','expired','failed') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'active',
  `started_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `paused_at` datetime DEFAULT NULL,
  `paused_until` date DEFAULT NULL,
  `pause_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `cancelled_at` datetime DEFAULT NULL,
  `cancellation_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `failed_at` datetime DEFAULT NULL,
  `failure_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `retry_count` int DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `subscription_code` (`subscription_code`),
  KEY `idx_subscription_user` (`user_id`),
  KEY `idx_subscription_billing` (`next_billing_date`,`status`),
  KEY `subscriptions_ibfk_2` (`payment_method_id`),
  CONSTRAINT `subscriptions_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `subscriptions_ibfk_2` FOREIGN KEY (`payment_method_id`) REFERENCES `payment_methods` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `subscriptions`
--

LOCK TABLES `subscriptions` WRITE;
/*!40000 ALTER TABLE `subscriptions` DISABLE KEYS */;
/*!40000 ALTER TABLE `subscriptions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `trainer_branches`
--

DROP TABLE IF EXISTS `trainer_branches`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `trainer_branches` (
  `id` int NOT NULL AUTO_INCREMENT,
  `trainer_id` int NOT NULL,
  `branch_id` int NOT NULL,
  `is_primary` tinyint(1) DEFAULT '0' COMMENT 'Cabang utama trainer',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_trainer_branch` (`trainer_id`,`branch_id`),
  KEY `idx_branch_trainers` (`branch_id`),
  CONSTRAINT `trainer_branches_ibfk_1` FOREIGN KEY (`trainer_id`) REFERENCES `trainers` (`id`) ON DELETE CASCADE,
  CONSTRAINT `trainer_branches_ibfk_2` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=14 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `trainer_branches`
--

LOCK TABLES `trainer_branches` WRITE;
/*!40000 ALTER TABLE `trainer_branches` DISABLE KEYS */;
INSERT INTO `trainer_branches` VALUES (1,1,1,1,'2026-01-29 13:19:05'),(2,1,2,0,'2026-01-29 13:19:05'),(3,2,1,1,'2026-01-29 13:19:05'),(4,2,3,0,'2026-01-29 13:19:05'),(5,3,1,1,'2026-12-20 13:29:14'),(6,3,2,0,'2026-12-20 13:29:14'),(7,4,2,1,'2026-12-20 13:29:14'),(8,4,3,0,'2026-12-20 13:29:14'),(9,5,3,1,'2026-12-20 13:29:14'),(10,5,1,0,'2026-12-20 13:29:14'),(11,6,1,1,'2026-12-20 13:29:14'),(12,7,3,1,'2026-12-20 13:29:14'),(13,7,2,0,'2026-12-20 13:29:14');
/*!40000 ALTER TABLE `trainer_branches` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `trainers`
--

DROP TABLE IF EXISTS `trainers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `trainers` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `specialization` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Strength, Cardio, Yoga, dll',
  `bio` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `certifications` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin COMMENT '["ACE Certified", "NASM CPT"]',
  `experience_years` int DEFAULT '0',
  `rate_per_session` decimal(12,2) DEFAULT NULL COMMENT 'Harga per session jika freelance',
  `commission_percentage` decimal(5,2) DEFAULT '0.00' COMMENT 'Komisi dari PT session',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `trainers_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `trainers_chk_1` CHECK (json_valid(`certifications`))
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `trainers`
--

LOCK TABLES `trainers` WRITE;
/*!40000 ALTER TABLE `trainers` DISABLE KEYS */;
INSERT INTO `trainers` VALUES (1,5,'Strength & Conditioning','Certified personal trainer dengan pengalaman 5 tahun di bidang strength training dan body transformation. Spesialis program fat loss dan muscle building.','[\"ACE Certified Personal Trainer\", \"NASM Performance Enhancement Specialist\", \"First Aid & CPR Certified\"]',5,250000.00,30.00,1,'2026-01-29 13:19:04','2026-12-19 15:39:06'),(2,11,'Yoga & Pilates','Certified yoga instructor dengan 4 tahun pengalaman','[\"RYT-200 Yoga Alliance\", \"Pilates Mat Certified\"]',4,500000.00,25.00,1,'2026-01-29 13:19:05','2026-02-13 11:48:07'),(3,25,'HIIT & Functional Training','Personal trainer yang fokus pada latihan fungsional dan HIIT untuk meningkatkan stamina, kekuatan, dan membakar lemak secara efektif. Senang membantu member yang sibuk mendapatkan hasil maksimal dengan sesi latihan yang singkat namun intens.','[\"ACE Certified Personal Trainer\", \"Functional Training Specialist\", \"First Aid & CPR Certified\"]',6,300000.00,30.00,1,'2026-12-20 13:29:14',NULL),(4,26,'Zumba & Dance Fitness','Instruktur dance fitness yang ceria dan penuh energi. Membuat latihan kardio terasa seperti pesta, cocok untuk kamu yang ingin bakar kalori sambil bersenang-senang tanpa merasa bosan.','[\"Licensed Zumba Instructor\", \"Aerobic & Dance Fitness Certified\"]',5,200000.00,25.00,1,'2026-12-20 13:29:14',NULL),(5,27,'Boxing & Body Combat','Mantan atlet tinju amatir yang kini melatih boxing dan body combat untuk kebugaran. Mengajarkan teknik dasar yang benar, footwork, dan kombinasi pukulan dengan pendekatan yang aman untuk pemula.','[\"Certified Boxing Fitness Coach\", \"Muay Thai Level 1 Instructor\", \"First Aid & CPR Certified\"]',7,350000.00,30.00,1,'2026-12-20 13:29:14',NULL),(6,28,'Pilates & Postur','Instruktur pilates yang berfokus pada kekuatan core, kelenturan, dan perbaikan postur. Berpengalaman mendampingi member dengan keluhan nyeri punggung ringan dan pekerja kantoran yang banyak duduk.','[\"Comprehensive Pilates Instructor (Mat & Reformer)\", \"Postural Assessment Certified\"]',6,400000.00,25.00,1,'2026-12-20 13:29:14',NULL),(7,29,'Weight Loss & Nutrition Coaching','Pelatih senior dengan pengalaman lebih dari 15 tahun di bidang penurunan berat badan dan pola makan sehat. Menyusun program latihan dan panduan nutrisi yang realistis agar hasilnya bertahan jangka panjang.','[\"NASM Certified Personal Trainer\", \"Precision Nutrition Level 1\", \"Weight Management Specialist\"]',15,300000.00,30.00,1,'2026-12-20 13:29:14',NULL);
/*!40000 ALTER TABLE `trainers` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `transaction_items`
--

DROP TABLE IF EXISTS `transaction_items`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transaction_items` (
  `id` int NOT NULL AUTO_INCREMENT,
  `transaction_id` int NOT NULL,
  `item_type` enum('membership','class_pass','pt_package','product','rental','service') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `item_id` int DEFAULT NULL COMMENT 'FK ke tabel terkait',
  `item_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `item_description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `quantity` int NOT NULL DEFAULT '1',
  `unit_price` decimal(12,2) NOT NULL,
  `discount_type` enum('percentage','fixed') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `discount_value` decimal(12,2) DEFAULT '0.00',
  `discount_amount` decimal(12,2) DEFAULT '0.00',
  `subtotal` decimal(12,2) NOT NULL,
  `trx_discount_amount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `promo_discount_amount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `voucher_discount_amount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `points_discount_amount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `net_amount` decimal(12,2) DEFAULT NULL,
  `discount_breakdown` json DEFAULT NULL,
  `metadata` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_transaction_item` (`transaction_id`),
  CONSTRAINT `transaction_items_ibfk_1` FOREIGN KEY (`transaction_id`) REFERENCES `transactions` (`id`) ON DELETE CASCADE,
  CONSTRAINT `transaction_items_chk_1` CHECK (json_valid(`metadata`))
) ENGINE=InnoDB AUTO_INCREMENT=17 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `transaction_items`
--

LOCK TABLES `transaction_items` WRITE;
/*!40000 ALTER TABLE `transaction_items` DISABLE KEYS */;
INSERT INTO `transaction_items` VALUES (1,1,'pt_package',4,'PT 20 Sessions',NULL,1,3500000.00,NULL,0.00,0.00,3500000.00,0.00,150000.00,0.00,0.00,3350000.00,'[{\"id\": 20, \"name\": \"PT Starter Pack\", \"type\": \"promo\", \"amount\": 150000.0}]','{\"details\": {\"id\": 4, \"name\": \"PT 20 Sessions\", \"session_count\": 20, \"valid_days\": 120, \"trainer_id\": null}, \"trainer_id\": 5}','2026-12-21 13:40:12'),(2,2,'product',2,'BCAA 300g',NULL,2,250000.00,NULL,0.00,0.00,500000.00,0.00,0.00,54113.00,0.00,445887.00,'[{\"id\": 11, \"code\": \"AKHIRTAHUN25K\", \"name\": \"AKHIRTAHUN25K\", \"type\": \"voucher\", \"amount\": 13528.0}, {\"id\": 14, \"code\": \"SUPLEMEN15\", \"name\": \"SUPLEMEN15\", \"type\": \"voucher\", \"amount\": 40585.0}]','{\"details\": {\"id\": 2, \"name\": \"BCAA 300g\", \"stock\": 100, \"is_rental\": 0}}','2026-12-21 13:46:58'),(3,2,'product',14,'Cold Brew Coffee 250ml',NULL,3,28000.00,NULL,0.00,0.00,84000.00,0.00,0.00,9091.00,0.00,74909.00,'[{\"id\": 11, \"code\": \"AKHIRTAHUN25K\", \"name\": \"AKHIRTAHUN25K\", \"type\": \"voucher\", \"amount\": 2273.0}, {\"id\": 14, \"code\": \"SUPLEMEN15\", \"name\": \"SUPLEMEN15\", \"type\": \"voucher\", \"amount\": 6818.0}]','{\"details\": {\"id\": 14, \"name\": \"Cold Brew Coffee 250ml\", \"stock\": 40, \"is_rental\": 0}}','2026-12-21 13:46:58'),(4,2,'product',13,'Electrolyte Drink Mix (5 Sachet)',NULL,2,30000.00,NULL,0.00,0.00,60000.00,0.00,0.00,6493.00,0.00,53507.00,'[{\"id\": 11, \"code\": \"AKHIRTAHUN25K\", \"name\": \"AKHIRTAHUN25K\", \"type\": \"voucher\", \"amount\": 1623.0}, {\"id\": 14, \"code\": \"SUPLEMEN15\", \"name\": \"SUPLEMEN15\", \"type\": \"voucher\", \"amount\": 4870.0}]','{\"details\": {\"id\": 13, \"name\": \"Electrolyte Drink Mix (5 Sachet)\", \"stock\": 60, \"is_rental\": 0}}','2026-12-21 13:46:58'),(5,2,'product',11,'Creatine Monohydrate 300g',NULL,1,280000.00,NULL,0.00,0.00,280000.00,0.00,0.00,30303.00,0.00,249697.00,'[{\"id\": 11, \"code\": \"AKHIRTAHUN25K\", \"name\": \"AKHIRTAHUN25K\", \"type\": \"voucher\", \"amount\": 7576.0}, {\"id\": 14, \"code\": \"SUPLEMEN15\", \"name\": \"SUPLEMEN15\", \"type\": \"voucher\", \"amount\": 22727.0}]','{\"details\": {\"id\": 11, \"name\": \"Creatine Monohydrate 300g\", \"stock\": 30, \"is_rental\": 0}}','2026-12-21 13:46:58'),(6,3,'product',2,'BCAA 300g',NULL,2,250000.00,NULL,0.00,0.00,500000.00,0.00,0.00,0.00,0.00,500000.00,NULL,'{\"details\": {\"id\": 2, \"name\": \"BCAA 300g\", \"stock\": 98, \"is_rental\": 0}}','2026-12-22 08:56:34'),(7,4,'product',2,'BCAA 300g',NULL,2,250000.00,NULL,0.00,0.00,500000.00,0.00,0.00,0.00,0.00,500000.00,NULL,'{\"details\": {\"id\": 2, \"name\": \"BCAA 300g\", \"stock\": 98, \"is_rental\": 0}}','2026-12-22 09:01:42'),(8,5,'product',2,'BCAA 300g',NULL,2,250000.00,NULL,0.00,0.00,500000.00,0.00,0.00,0.00,0.00,500000.00,NULL,'{\"details\": {\"id\": 2, \"name\": \"BCAA 300g\", \"stock\": 98, \"is_rental\": 0}}','2026-12-22 09:06:26'),(9,5,'product',14,'Cold Brew Coffee 250ml',NULL,2,28000.00,NULL,0.00,0.00,56000.00,0.00,0.00,0.00,0.00,56000.00,NULL,'{\"details\": {\"id\": 14, \"name\": \"Cold Brew Coffee 250ml\", \"stock\": 37, \"is_rental\": 0}}','2026-12-22 09:06:26'),(10,6,'membership',1,'Daily Pass',NULL,1,50000.00,NULL,0.00,0.00,50000.00,0.00,10000.00,0.00,0.00,40000.00,'[{\"id\": 18, \"name\": \"Promo Akhir Tahun\", \"type\": \"promo\", \"amount\": 10000.0}]','{\"details\": {\"id\": 1, \"name\": \"Daily Pass\", \"package_type\": \"daily\", \"duration_days\": 1, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:21:25'),(11,7,'membership',1,'Daily Pass',NULL,1,50000.00,NULL,0.00,0.00,50000.00,0.00,0.00,0.00,0.00,50000.00,NULL,'{\"details\": {\"id\": 1, \"name\": \"Daily Pass\", \"package_type\": \"daily\", \"duration_days\": 1, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:24:35'),(12,8,'membership',6,'Quarterly Basic',NULL,1,800000.00,NULL,0.00,0.00,800000.00,0.00,0.00,0.00,0.00,800000.00,NULL,'{\"details\": {\"id\": 6, \"name\": \"Quarterly Basic\", \"package_type\": \"quarterly\", \"duration_days\": 90, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:26:49'),(13,9,'membership',6,'Quarterly Basic',NULL,1,800000.00,NULL,0.00,0.00,800000.00,0.00,50000.00,0.00,0.00,750000.00,'[{\"id\": 23, \"name\": \"Bonus Belanja Akhir Tahun\", \"type\": \"promo\", \"amount\": 50000.0}]','{\"details\": {\"id\": 6, \"name\": \"Quarterly Basic\", \"package_type\": \"quarterly\", \"duration_days\": 90, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:27:32'),(14,10,'membership',5,'VIP Monthly',NULL,1,1000000.00,NULL,0.00,0.00,1000000.00,0.00,200000.00,0.00,0.00,800000.00,'[{\"id\": 18, \"name\": \"Promo Akhir Tahun\", \"type\": \"promo\", \"amount\": 200000.0}]','{\"details\": {\"id\": 5, \"name\": \"VIP Monthly\", \"package_type\": \"monthly\", \"duration_days\": 30, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:30:47'),(15,11,'membership',1,'Daily Pass',NULL,1,50000.00,NULL,0.00,0.00,50000.00,0.00,0.00,0.00,0.00,50000.00,NULL,'{\"details\": {\"id\": 1, \"name\": \"Daily Pass\", \"package_type\": \"daily\", \"duration_days\": 1, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:31:50'),(16,12,'membership',1,'Daily Pass',NULL,1,50000.00,NULL,0.00,0.00,50000.00,0.00,0.00,0.00,0.00,50000.00,NULL,'{\"details\": {\"id\": 1, \"name\": \"Daily Pass\", \"package_type\": \"daily\", \"duration_days\": 1, \"visit_quota\": null, \"class_quota\": null}}','2026-12-22 09:33:19');
/*!40000 ALTER TABLE `transaction_items` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `transaction_sequences`
--

DROP TABLE IF EXISTS `transaction_sequences`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transaction_sequences` (
  `branch_code` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `seq_date` date NOT NULL,
  `last_no` int NOT NULL DEFAULT '0',
  PRIMARY KEY (`branch_code`,`seq_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `transaction_sequences`
--

LOCK TABLES `transaction_sequences` WRITE;
/*!40000 ALTER TABLE `transaction_sequences` DISABLE KEYS */;
INSERT INTO `transaction_sequences` VALUES ('JKT','2026-12-21',2),('JKT','2026-12-22',10);
/*!40000 ALTER TABLE `transaction_sequences` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `transactions`
--

DROP TABLE IF EXISTS `transactions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transactions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `branch_id` int NOT NULL COMMENT 'Cabang tempat transaksi',
  `transaction_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `user_id` int DEFAULT NULL COMMENT 'Member yang beli (NULL untuk walk-in)',
  `staff_id` int DEFAULT NULL COMMENT 'Kasir/staff',
  `customer_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Nama customer walk-in',
  `customer_phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `customer_email` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `subtotal` decimal(12,2) NOT NULL DEFAULT '0.00',
  `discount_type` enum('percentage','fixed') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `discount_value` decimal(12,2) DEFAULT '0.00',
  `discount_amount` decimal(12,2) DEFAULT '0.00',
  `subtotal_after_discount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `tax_percentage` decimal(5,2) DEFAULT '0.00',
  `tax_amount` decimal(12,2) DEFAULT '0.00',
  `service_charge_percentage` decimal(5,2) DEFAULT '0.00',
  `service_charge_amount` decimal(12,2) DEFAULT '0.00',
  `grand_total` decimal(12,2) NOT NULL DEFAULT '0.00',
  `payment_method` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `payment_status` enum('pending','paid','failed','refunded','partial') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'pending',
  `failure_type` enum('rejected','cancelled','expired') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Jenis kegagalan saat payment_status=failed',
  `failure_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Alasan ditolak/dibatalkan/kedaluwarsa',
  `failed_at` datetime DEFAULT NULL COMMENT 'Waktu ditolak/dibatalkan/kedaluwarsa',
  `failed_by` int DEFAULT NULL,
  `paid_amount` decimal(12,2) DEFAULT '0.00',
  `refund_amount` decimal(12,2) DEFAULT NULL,
  `refunded_at` datetime DEFAULT NULL,
  `refunded_by` int DEFAULT NULL,
  `refund_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `change_amount` decimal(12,2) DEFAULT '0.00',
  `paid_at` datetime DEFAULT NULL,
  `promo_ids` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `promo_discount` decimal(12,2) DEFAULT '0.00' COMMENT 'Jumlah diskon dari promo',
  `voucher_codes` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `voucher_discount` decimal(12,2) DEFAULT '0.00' COMMENT 'Jumlah diskon dari voucher',
  `discount_breakdown` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci COMMENT 'Rincian diskon per promo/voucher (JSON)',
  `notes` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `payment_proof` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Path bukti pembayaran',
  `payment_submitted_at` datetime DEFAULT NULL COMMENT 'Waktu member submit pembayaran',
  `approved_by` int DEFAULT NULL COMMENT 'Staff yang approve pembayaran',
  `approved_at` datetime DEFAULT NULL,
  `points_used` int NOT NULL DEFAULT '0',
  `points_discount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `points_earned` int NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  UNIQUE KEY `transaction_code` (`transaction_code`),
  KEY `idx_transaction_branch` (`branch_id`),
  KEY `idx_transaction_user` (`user_id`),
  KEY `idx_transaction_date` (`created_at`),
  KEY `idx_transaction_status` (`payment_status`),
  KEY `transactions_ibfk_2` (`staff_id`),
  KEY `transactions_ibfk_3` (`approved_by`),
  CONSTRAINT `transactions_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `transactions_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `transactions_ibfk_2` FOREIGN KEY (`staff_id`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `transactions_ibfk_3` FOREIGN KEY (`approved_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=13 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `transactions`
--

LOCK TABLES `transactions` WRITE;
/*!40000 ALTER TABLE `transactions` DISABLE KEYS */;
INSERT INTO `transactions` VALUES (1,1,'SI-JKT-261221-0001',22,NULL,NULL,NULL,NULL,3500000.00,NULL,0.00,150000.00,3350000.00,11.00,368500.00,5.00,167500.00,3886000.00,'cash','paid',NULL,NULL,NULL,NULL,3886000.00,NULL,NULL,NULL,NULL,0.00,'2026-12-21 13:47:13','[20]',150000.00,NULL,0.00,'{\"promos\": [{\"id\": 20, \"name\": \"PT Starter Pack\", \"amount\": 150000.0}], \"vouchers\": []}',NULL,'2026-12-21 13:40:12','2026-12-21 22:11:57',NULL,NULL,3,'2026-12-21 13:47:13',0,0.00,0),(2,1,'SI-JKT-261221-0002',NULL,3,'Walk-in Customer',NULL,NULL,924000.00,NULL,0.00,100000.00,824000.00,11.00,90640.00,5.00,41200.00,955840.00,'cash','paid',NULL,NULL,NULL,NULL,955840.00,NULL,NULL,NULL,NULL,0.00,'2026-12-21 13:46:58',NULL,0.00,'[\"AKHIRTAHUN25K\", \"SUPLEMEN15\"]',100000.00,'{\"promos\": [], \"vouchers\": [{\"id\": 11, \"code\": \"AKHIRTAHUN25K\", \"amount\": 25000.0}, {\"id\": 14, \"code\": \"SUPLEMEN15\", \"amount\": 75000.0}]}',NULL,'2026-12-21 13:46:58','2026-12-21 22:11:57',NULL,NULL,3,'2026-12-21 13:46:58',0,0.00,0),(3,1,'SI-JKT-261222-0001',NULL,1,'Walk-in Customer',NULL,NULL,500000.00,NULL,0.00,0.00,500000.00,11.00,55000.00,5.00,25000.00,580000.00,'qris','failed','rejected','salah','2026-12-22 08:59:48',1,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 08:56:34','2026-12-22 08:59:48',NULL,NULL,NULL,NULL,0,0.00,0),(4,1,'SI-JKT-261222-0002',NULL,1,'Walk-in Customer',NULL,NULL,500000.00,NULL,0.00,0.00,500000.00,11.00,55000.00,5.00,25000.00,580000.00,'qris','failed','rejected','gagal','2026-12-22 09:06:16',1,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 09:01:42','2026-12-22 09:06:16',NULL,NULL,NULL,NULL,0,0.00,0),(5,1,'SI-JKT-261222-0003',NULL,1,'Walk-in Customer',NULL,NULL,556000.00,NULL,0.00,0.00,556000.00,11.00,61160.00,5.00,27800.00,644960.00,'qris','pending',NULL,NULL,NULL,NULL,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 09:06:26',NULL,NULL,NULL,NULL,NULL,0,0.00,0),(6,1,'SI-JKT-261222-0004',22,NULL,NULL,NULL,NULL,50000.00,NULL,0.00,10000.00,40000.00,11.00,4400.00,5.00,2000.00,46400.00,'cash','failed','cancelled','Dibatalkan oleh member','2026-12-22 09:24:22',22,0.00,NULL,NULL,NULL,NULL,0.00,NULL,'[18]',10000.00,NULL,0.00,'{\"promos\": [{\"id\": 18, \"name\": \"Promo Akhir Tahun\", \"amount\": 10000.0}], \"vouchers\": []}',NULL,'2026-12-22 09:21:25','2026-12-22 09:24:22',NULL,NULL,NULL,NULL,0,0.00,0),(7,1,'SI-JKT-261222-0005',22,NULL,NULL,NULL,NULL,50000.00,NULL,0.00,0.00,50000.00,11.00,5500.00,5.00,2500.00,58000.00,'cash','failed','cancelled','Dibatalkan oleh member','2026-12-22 09:27:01',22,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 09:24:35','2026-12-22 09:27:01',NULL,NULL,NULL,NULL,0,0.00,0),(8,1,'SI-JKT-261222-0006',22,NULL,NULL,NULL,NULL,800000.00,NULL,0.00,0.00,800000.00,11.00,88000.00,5.00,40000.00,928000.00,'cash','failed','cancelled','Dibatalkan oleh member','2026-12-22 09:27:06',22,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 09:26:49','2026-12-22 09:27:06',NULL,NULL,NULL,NULL,0,0.00,0),(9,1,'SI-JKT-261222-0007',22,NULL,NULL,NULL,NULL,800000.00,NULL,0.00,50000.00,750000.00,11.00,82500.00,5.00,37500.00,870000.00,'cash','pending',NULL,NULL,NULL,NULL,0.00,NULL,NULL,NULL,NULL,0.00,NULL,'[23]',50000.00,NULL,0.00,'{\"promos\": [{\"id\": 23, \"name\": \"Bonus Belanja Akhir Tahun\", \"amount\": 50000.0}], \"vouchers\": []}',NULL,'2026-12-22 09:27:32',NULL,NULL,NULL,NULL,NULL,0,0.00,0),(10,1,'SI-JKT-261222-0008',22,NULL,NULL,NULL,NULL,1000000.00,NULL,0.00,200000.00,800000.00,11.00,88000.00,5.00,40000.00,928000.00,'cash','pending',NULL,NULL,NULL,NULL,0.00,NULL,NULL,NULL,NULL,0.00,NULL,'[18]',200000.00,NULL,0.00,'{\"promos\": [{\"id\": 18, \"name\": \"Promo Akhir Tahun\", \"amount\": 200000.0}], \"vouchers\": []}',NULL,'2026-12-22 09:30:47',NULL,NULL,NULL,NULL,NULL,0,0.00,0),(11,1,'SI-JKT-261222-0009',22,NULL,NULL,NULL,NULL,50000.00,NULL,0.00,0.00,50000.00,11.00,5500.00,5.00,2500.00,58000.00,'cash','pending',NULL,NULL,NULL,NULL,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 09:31:50',NULL,NULL,NULL,NULL,NULL,0,0.00,0),(12,1,'SI-JKT-261222-0010',22,NULL,NULL,NULL,NULL,50000.00,NULL,0.00,0.00,50000.00,11.00,5500.00,5.00,2500.00,58000.00,'cash','pending',NULL,NULL,NULL,NULL,0.00,NULL,NULL,NULL,NULL,0.00,NULL,NULL,0.00,NULL,0.00,NULL,NULL,'2026-12-22 09:33:19',NULL,NULL,NULL,NULL,NULL,0,0.00,0);
/*!40000 ALTER TABLE `transactions` ENABLE KEYS */;
UNLOCK TABLES;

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
  `terms_accepted_at` datetime DEFAULT NULL,
  `terms_version` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `disclaimer_accepted_at` datetime DEFAULT NULL,
  `disclaimer_version` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `points_balance` int NOT NULL DEFAULT '0',
  `referral_code` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`),
  UNIQUE KEY `uq_users_referral_code` (`referral_code`),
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
INSERT INTO `users` VALUES (1,'Super Admin','superadmin@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567890',NULL,NULL,NULL,NULL,NULL,NULL,NULL,1,1,1,'$2b$12$0CptbPZCh8D/270Q60rCH.FZmW6Os..0RRAU5enP29Thy1i0wgtI6',1,1,0,NULL,222,0,NULL,'2026-01-29 13:19:04','2026-12-22 09:20:52',NULL,NULL,NULL,NULL,NULL,0,NULL),(2,'Admin Gym','admin@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567891',NULL,NULL,NULL,NULL,NULL,NULL,NULL,2,1,1,'$2b$12$0CptbPZCh8D/270Q60rCH.FZmW6Os..0RRAU5enP29Thy1i0wgtI6',1,1,0,NULL,29,0,NULL,'2026-01-29 13:19:04','2026-12-21 12:03:18',NULL,NULL,NULL,NULL,NULL,0,NULL),(3,'Staff Kasir','staff@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567892',NULL,NULL,NULL,NULL,NULL,NULL,NULL,5,1,1,'$2b$12$0CptbPZCh8D/270Q60rCH.FZmW6Os..0RRAU5enP29Thy1i0wgtI6',1,1,0,NULL,51,0,NULL,'2026-01-29 13:19:04','2026-12-21 14:45:15',NULL,NULL,NULL,NULL,NULL,0,NULL),(4,'Member User','member@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567893',NULL,NULL,NULL,NULL,NULL,NULL,NULL,3,NULL,1,NULL,1,1,0,NULL,19,0,NULL,'2026-01-29 13:19:04','2026-12-21 12:03:19',NULL,NULL,NULL,NULL,NULL,0,NULL),(5,'Coach Eko','trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567894',NULL,NULL,NULL,NULL,NULL,NULL,NULL,4,2,1,NULL,1,1,0,NULL,10,0,NULL,'2026-01-29 13:19:04','2026-12-19 15:36:19',NULL,NULL,NULL,NULL,NULL,0,NULL),(6,'Budi Santoso','budi.santoso@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567001',NULL,'1990-05-15','male','Jl. Merdeka No. 45, Jakarta Selatan',NULL,NULL,NULL,3,2,1,NULL,1,1,0,NULL,3,0,NULL,'2026-01-29 13:19:05','2026-12-20 11:28:18',NULL,NULL,NULL,NULL,NULL,0,NULL),(7,'Siti Rahayu','siti.rahayu@email.com','$2b$12$CUuIwB9SavxTy2VZciI2ju/.z3UWPEe6y2pRl08FbElbr4UmaG5QG','081234567002',NULL,'1988-08-22','female','Jl. Sudirman No. 100, Jakarta Pusat',NULL,NULL,NULL,3,1,1,NULL,1,1,0,NULL,55,0,NULL,'2026-01-29 13:19:05','2026-02-12 10:46:18',NULL,NULL,NULL,NULL,NULL,0,NULL),(8,'Andi Wijaya','andi.wijaya@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567003',NULL,'1995-03-10','male','Jl. Gatot Subroto No. 50, Jakarta Selatan',NULL,NULL,NULL,3,2,1,NULL,1,1,0,NULL,4,0,NULL,'2026-01-29 13:19:05','2026-12-20 11:28:41',NULL,NULL,NULL,NULL,NULL,0,NULL),(9,'Dewi Lestari','dewi.lestari@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567004',NULL,'1992-12-01','female','Jl. Ahmad Yani No. 75, Jakarta Timur',NULL,NULL,NULL,3,NULL,1,NULL,1,1,0,NULL,2,0,NULL,'2026-01-29 13:19:05','2026-12-19 17:02:50',NULL,NULL,NULL,NULL,NULL,0,NULL),(10,'Rudi Hermawan','rudi.hermawan@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567005',NULL,'1985-07-20','male','Jl. Thamrin No. 30, Jakarta Pusat',NULL,NULL,NULL,3,NULL,1,NULL,1,1,0,NULL,1,0,NULL,'2026-01-29 13:19:05','2026-02-11 16:40:20',NULL,NULL,NULL,NULL,NULL,0,NULL),(11,'Coach Maya','maya.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567006',NULL,'1991-04-18','female','Jl. Kemang Raya No. 10, Jakarta Selatan',NULL,NULL,NULL,4,1,1,NULL,1,1,0,NULL,29,0,NULL,'2026-01-29 13:19:05','2026-12-22 05:50:27',NULL,NULL,NULL,NULL,NULL,0,NULL),(12,'Lisa Permata','lisa.permata@email.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081355556666',NULL,NULL,NULL,NULL,NULL,NULL,NULL,3,NULL,1,NULL,0,1,0,NULL,1,0,NULL,'2026-01-20 11:00:00','2026-02-10 14:01:59',NULL,NULL,NULL,NULL,NULL,0,NULL),(22,'Yoga Nurrahman','yoga.nurrahman@outlook.com','$2b$12$7NzxKLbNHA4foQrftVX4CuTpHwhcjDQW0m/FlWBHcl00okghPk4MG','08570188846',NULL,NULL,NULL,'Jl. Panglima Polim Blok A No.6, RT.003/RW.005, Poris Plawad Utara, Kec. Cipondoh, Kota Tangerang, Banten 15141, Indonesia, Poris Plawad Utara, Kecamatan Cipondoh, Kota Tangerang, Banten, 15141',NULL,NULL,NULL,3,1,1,NULL,0,1,0,NULL,165,0,NULL,'2026-02-11 10:22:13','2026-12-22 09:20:59','2026-12-21 01:42:07',NULL,NULL,NULL,NULL,512000,'YOGABH82'),(25,'Coach Raka Pratama','raka.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567101',NULL,NULL,'male',NULL,NULL,NULL,NULL,4,1,1,NULL,0,1,0,NULL,4,0,NULL,'2026-12-20 13:29:14','2026-12-20 21:45:45',NULL,NULL,NULL,NULL,NULL,0,NULL),(26,'Coach Sinta Dewi','sinta.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567102',NULL,NULL,'female',NULL,NULL,NULL,NULL,4,2,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL),(27,'Coach Dimas Saputra','dimas.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567103',NULL,NULL,'male',NULL,NULL,NULL,NULL,4,3,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL),(28,'Coach Laras Anindya','laras.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567104',NULL,NULL,'female',NULL,NULL,NULL,NULL,4,1,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL),(29,'Coach Bayu Hartono','bayu.trainer@moolaigym.com','$2b$12$dVPYGZnk0XjrzO3gBeyh7uxiR7kBvwfXZFmtqplj.ePFJ8rMjYaXi','081234567105',NULL,NULL,'male',NULL,NULL,NULL,NULL,4,3,1,NULL,0,1,0,NULL,1,0,NULL,'2026-12-20 13:29:14',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL);
/*!40000 ALTER TABLE `users` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `vouchers`
--

DROP TABLE IF EXISTS `vouchers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `vouchers` (
  `id` int NOT NULL AUTO_INCREMENT,
  `code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `voucher_type` enum('percentage','fixed','free_item') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `discount_value` decimal(12,2) DEFAULT '0.00',
  `min_purchase` decimal(12,2) DEFAULT '0.00',
  `max_discount` decimal(12,2) DEFAULT NULL,
  `applicable_to` enum('all','membership','class','pt','product') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'all',
  `applicable_items` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin COMMENT 'Specific item IDs',
  `start_date` datetime NOT NULL,
  `end_date` datetime NOT NULL,
  `usage_limit` int DEFAULT '1',
  `usage_count` int DEFAULT '0',
  `is_single_use` tinyint(1) DEFAULT '1' COMMENT 'Sekali pakai per user',
  `is_stackable` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `code` (`code`)
) ENGINE=InnoDB AUTO_INCREMENT=16 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `vouchers`
--

LOCK TABLES `vouchers` WRITE;
/*!40000 ALTER TABLE `vouchers` DISABLE KEYS */;
INSERT INTO `vouchers` VALUES (1,'CLASSFIT20','percentage',20.00,100000.00,100000.00,'class',NULL,'2026-01-01 00:00:00','2026-01-31 23:59:59',50,0,1,1,1,'2026-01-01 00:00:00','2026-12-19 21:16:49'),(2,'NEWMEMBER50K','fixed',50000.00,200000.00,NULL,'all',NULL,'2026-01-01 00:00:00','2026-12-31 23:59:59',100,0,1,1,1,'2026-01-01 00:00:00',NULL),(3,'WELCOME15','percentage',15.00,200000.00,150000.00,'membership',NULL,'2026-01-01 00:00:00','2026-06-30 23:59:59',100,0,1,1,1,'2026-01-01 00:00:00','2026-02-09 10:20:41'),(4,'SUPLEMEN10','percentage',10.00,50000.00,50000.00,'product',NULL,'2026-02-01 00:00:00','2026-02-28 23:59:59',80,0,0,1,1,'2026-02-01 00:00:00','2026-12-19 21:16:49'),(5,'PTBONUS500K','fixed',500000.00,2000000.00,NULL,'pt',NULL,'2026-02-01 00:00:00','2026-03-31 23:59:59',30,0,1,1,1,'2026-02-01 00:00:00','2026-02-09 10:20:41'),(6,'VALENTINE25','percentage',25.00,100000.00,250000.00,'all',NULL,'2026-02-10 00:00:00','2026-02-16 23:59:59',200,0,1,1,1,'2026-02-10 00:00:00','2026-02-09 10:20:41'),(7,'RAMADHAN30','percentage',30.00,200000.00,300000.00,'membership',NULL,'2026-03-01 00:00:00','2026-03-31 23:59:59',300,0,1,1,1,'2026-02-01 00:00:00','2026-02-09 10:20:41'),(8,'REFERRAL25K','fixed',25000.00,100000.00,NULL,'all',NULL,'2026-01-01 00:00:00','2026-12-31 23:59:59',500,0,1,1,1,'2026-01-01 00:00:00','2026-12-19 21:16:49'),(9,'BIRTHDAY100K','fixed',100000.00,300000.00,NULL,'all',NULL,'2026-01-01 00:00:00','2026-12-31 23:59:59',1000,0,1,1,1,'2026-01-01 00:00:00','2026-12-19 15:40:43'),(10,'FLASHSALE50','percentage',50.00,500000.00,500000.00,'membership',NULL,'2026-02-14 00:00:00','2026-02-14 23:59:59',10,0,1,1,1,'2026-02-10 00:00:00','2026-02-13 11:11:53'),(11,'AKHIRTAHUN25K','fixed',25000.00,200000.00,NULL,'all',NULL,'2026-12-20 00:00:00','2027-01-05 23:59:59',300,1,1,1,1,'2026-12-20 23:29:31','2026-12-21 13:46:57'),(12,'KELAS10','percentage',10.00,0.00,50000.00,'class',NULL,'2026-12-20 00:00:00','2027-01-31 23:59:59',200,0,1,1,1,'2026-12-20 23:29:31',NULL),(13,'PTHEMAT200K','fixed',200000.00,1500000.00,NULL,'pt',NULL,'2026-12-20 00:00:00','2027-01-31 23:59:59',50,0,1,0,1,'2026-12-20 23:29:31',NULL),(14,'SUPLEMEN15','percentage',15.00,0.00,75000.00,'product',NULL,'2026-12-20 00:00:00','2027-01-31 23:59:59',200,1,1,1,1,'2026-12-20 23:29:31','2026-12-21 13:46:57'),(15,'FRIEND50K','fixed',50000.00,300000.00,NULL,'membership',NULL,'2026-12-20 00:00:00','2027-03-31 23:59:59',500,0,1,1,1,'2026-12-20 23:29:31',NULL);
/*!40000 ALTER TABLE `vouchers` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-22  9:43:28
