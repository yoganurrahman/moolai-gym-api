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

SET @@GLOBAL.GTID_PURGED=/*!80000 '+'*/ 'e561258c-746d-11f1-8df9-e9f40c5fb980:1-107848';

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
  `payment_method` enum('cash','transfer','qris','card','ewallet','other') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `payment_status` enum('pending','paid','failed','refunded','partial') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'pending',
  `failure_type` enum('rejected','cancelled','expired') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Jenis kegagalan saat payment_status=failed',
  `failure_reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Alasan ditolak/dibatalkan/kedaluwarsa',
  `failed_at` datetime DEFAULT NULL COMMENT 'Waktu ditolak/dibatalkan/kedaluwarsa',
  `paid_amount` decimal(12,2) DEFAULT '0.00',
  `refund_amount` decimal(12,2) DEFAULT NULL,
  `refunded_at` datetime DEFAULT NULL,
  `refunded_by` int DEFAULT NULL,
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
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `transactions`
--

LOCK TABLES `transactions` WRITE;
/*!40000 ALTER TABLE `transactions` DISABLE KEYS */;
INSERT INTO `transactions` VALUES (1,1,'TRX-JKT-20261221134012-2F2B',22,NULL,NULL,NULL,NULL,3500000.00,NULL,0.00,150000.00,3350000.00,11.00,368500.00,5.00,167500.00,3886000.00,'cash','paid',NULL,NULL,NULL,3886000.00,NULL,NULL,NULL,0.00,'2026-12-21 13:47:13','[20]',150000.00,NULL,0.00,'{\"promos\": [{\"id\": 20, \"name\": \"PT Starter Pack\", \"amount\": 150000.0}], \"vouchers\": []}','Self-checkout\n[APPROVED] by staff #3','2026-12-21 13:40:12','2026-12-21 13:47:13',NULL,NULL,3,'2026-12-21 13:47:13'),(2,1,'TRX-JKT-20261221134657-26F9',NULL,3,'Walk-in Customer',NULL,NULL,924000.00,NULL,0.00,100000.00,824000.00,11.00,90640.00,5.00,41200.00,955840.00,'cash','paid',NULL,NULL,NULL,955840.00,NULL,NULL,NULL,0.00,'2026-12-21 13:46:58',NULL,0.00,'[\"AKHIRTAHUN25K\", \"SUPLEMEN15\"]',100000.00,'{\"promos\": [], \"vouchers\": [{\"id\": 11, \"code\": \"AKHIRTAHUN25K\", \"amount\": 25000.0}, {\"id\": 14, \"code\": \"SUPLEMEN15\", \"amount\": 75000.0}]}','\n[PAID-CASH] by staff #3 - Tunai di kasir','2026-12-21 13:46:58','2026-12-21 13:46:58',NULL,NULL,3,'2026-12-21 13:46:58');
/*!40000 ALTER TABLE `transactions` ENABLE KEYS */;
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

-- Dump completed on 2026-12-21 14:06:27
