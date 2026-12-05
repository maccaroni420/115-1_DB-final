-- =====================================================================
-- 04_indexes.sql  【DB v4】 效能索引
-- 與 PK / UNIQUE（01、02）分開，方便效能實驗：
--   先只套用 01–03 量測基準，再套用本檔比較前後差異（見 db/perf/）。
-- PostgreSQL 不會自動為 FK 欄位建立索引，因此常用的 FK 也在這裡建立。
-- =====================================================================

-- 寵物：依飼主 / 收容所列出（只索引有效檔案）
CREATE INDEX ix_pet_owner   ON pet (owner_id)   WHERE status = 'ACTIVE';
CREATE INDEX ix_pet_shelter ON pet (shelter_id) WHERE status = 'ACTIVE';

-- 待領養動物瀏覽與篩選
CREATE INDEX ix_animal_browse  ON shelter_animal (status, kind, shelter_id);
CREATE INDEX ix_animal_shelter ON shelter_animal (shelter_id);
CREATE INDEX ix_shelter_area   ON shelter (area_id);

-- 員工帳號依收容所查詢
CREATE INDEX ix_account_shelter ON account (shelter_id) WHERE role = 'STAFF';

-- 最新體重：PK (pet_id, recorded_at) 已可反向掃描；
-- 此覆蓋索引只含有體重的紀錄，可做 index-only scan
CREATE INDEX ix_petrecord_weight
    ON pet_record (pet_id, recorded_at DESC)
    INCLUDE (weight_kg)
    WHERE weight_kg IS NOT NULL;

-- 健康狀況：推薦時只取持續中的狀況
CREATE INDEX ix_petcond_active    ON pet_condition (pet_id) WHERE status = 'ACTIVE';
CREATE INDEX ix_petcond_condition ON pet_condition (condition_id);

-- 飲食歷程
CREATE INDEX ix_diet_pet     ON diet_record (pet_id, start_date DESC);
CREATE INDEX ix_diet_product ON diet_record (product_id) WHERE product_id IS NOT NULL;

-- 推薦紀錄
CREATE INDEX ix_rec_pet_time       ON recommendation (pet_id, rec_time DESC);
CREATE INDEX ix_rec_time           ON recommendation (rec_time);
CREATE INDEX ix_recitem_product    ON recommendation_item (product_id);
CREATE INDEX ix_reccond_condition  ON recommendation_condition (condition_id);

-- 回饋
CREATE INDEX ix_feedback_product ON feedback (product_id);
CREATE INDEX ix_feedback_pet     ON feedback (pet_id, feedback_date DESC);

-- 產品目錄篩選與推薦的硬篩選
CREATE INDEX ix_product_filter ON product (species, category) WHERE status = 'ON_SALE';
CREATE INDEX ix_package_product
    ON product_package (product_id, list_price)
    WHERE status = 'ON_SALE';
CREATE INDEX ix_prodcond_condition  ON product_condition (condition_id);
CREATE INDEX ix_prodbreed_breed     ON product_breed (breed_id);
CREATE INDEX ix_proding_ingredient  ON product_ingredient (ingredient_id);

-- 領養移轉
CREATE INDEX ix_transfer_adopter ON adoption_transfer (adopter_id, status);
CREATE INDEX ix_transfer_shelter ON adoption_transfer (shelter_id, created_at DESC);

-- 合作申請審核佇列
CREATE INDEX ix_application_result  ON shelter_application (result, submitted_at);
CREATE INDEX ix_application_shelter ON shelter_application (shelter_id);

-- 同步紀錄（最新在前）
CREATE INDEX ix_sync_started ON sync_log (started_at DESC);

-- 飼料總結：依收容所／飼主列出歷次總結；GROUP_SUMMARY_PET 依寵物與推薦反查
CREATE INDEX ix_summary_shelter ON group_summary (shelter_id, created_at DESC) WHERE shelter_id IS NOT NULL;
CREATE INDEX ix_summary_owner   ON group_summary (owner_id, created_at DESC)   WHERE owner_id IS NOT NULL;
CREATE INDEX ix_gsp_pet         ON group_summary_pet (pet_id);
CREATE INDEX ix_gsp_rec         ON group_summary_pet (rec_id) WHERE rec_id IS NOT NULL;

-- 【v4】餵食表查詢：推薦時依 (產品, 餵食方式, 體態, 活動量) 取出候選格子再比對重量／月齡
CREATE INDEX ix_guide_lookup ON feeding_guide (product_id, feed_mode, body_condition, activity_level);
-- 【v4】過敏排除：由過敏原類別反查成分，再反查產品（ix_proding_ingredient）
CREATE INDEX ix_ingallergen_group ON ingredient_allergen (allergen_group);
-- 【v4】犬產品體型篩選；官方搭配反查
CREATE INDEX ix_prodsize_size   ON product_size (adult_size);
CREATE INDEX ix_pair_partner    ON product_pair (partner_product_id);
