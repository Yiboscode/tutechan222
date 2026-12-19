-- Optional on an existing production database. Apply once on MySQL 8.0.23+ after rehearsing on a copy.
-- Only the dedicated, marked preview installs this automatically. INVISIBLE preserves SELECT * and inserts.
ALTER TABLE products
    ADD COLUMN ly_listed_good TINYINT GENERATED ALWAYS AS (status='approved' AND kind='goods') VIRTUAL INVISIBLE,
    ADD COLUMN ly_short_category VARCHAR(100) GENERATED ALWAYS AS (IF(CHAR_LENGTH(category)<=100,category,NULL)) VIRTUAL INVISIBLE,
    ADD INDEX ly_goods_count (ly_listed_good, city_id, merchant_id, ly_short_category),
    ADD INDEX ly_goods_type (ly_listed_good, ly_short_category, created_at DESC, id, city_id, merchant_id),
    ADD INDEX ly_goods_newest (ly_listed_good, created_at DESC, id),
    ADD INDEX ly_goods_city (ly_listed_good, city_id, created_at DESC, id);
