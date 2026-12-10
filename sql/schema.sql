-- Table written by src/etl/load.py. Primary key (timestamp, region) makes re-runs upsert instead of duplicate.
-- timestamp is naive NEM market time (AEST, UTC+10, no daylight saving).
CREATE TABLE IF NOT EXISTS `electricity_prices` (
  `timestamp` datetime NOT NULL,
  `region` varchar(50) NOT NULL,
  `demand` decimal(12,2) DEFAULT NULL,
  `price` decimal(10,4) DEFAULT NULL,
  `temperature` decimal(5,2) DEFAULT NULL,
  PRIMARY KEY (`timestamp`,`region`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
