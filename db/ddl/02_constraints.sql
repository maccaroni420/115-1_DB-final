-- =====================================================================
-- 02_constraints.sql  【DB v4】 值域 CHECK、單列規則 CHECK、UNIQUE、部分唯一索引
-- 命名：ck_<table>_<規則>、uq_<table>_<欄位>
-- =====================================================================

-- ---------- area ----------
ALTER TABLE area
    ADD CONSTRAINT uq_area_name UNIQUE (area_name);

-- ---------- shelter ----------
ALTER TABLE shelter
    ADD CONSTRAINT ck_shelter_partner_status
        CHECK (partner_status IN ('NONE','PENDING','APPROVED','REJECTED','SUSPENDED'));

-- ---------- account ----------
ALTER TABLE account
    ADD CONSTRAINT uq_account_email UNIQUE (email),
    ADD CONSTRAINT ck_account_role
        CHECK (role IN ('USER','STAFF','ADMIN')),
    ADD CONSTRAINT ck_account_status
        CHECK (status IN ('PENDING','ACTIVE','SUSPENDED','DELETED')),
    -- STAFF 必須有任職收容所；其他角色不可有
    ADD CONSTRAINT ck_account_staff_shelter
        CHECK ((role = 'STAFF') = (shelter_id IS NOT NULL));

-- ---------- shelter_application ----------
ALTER TABLE shelter_application
    ADD CONSTRAINT ck_application_result
        CHECK (result IN ('PENDING','APPROVED','REJECTED')),
    -- PENDING 時審核人與審核時間皆為空；否則兩者皆非空
    ADD CONSTRAINT ck_application_review_fields
        CHECK ((result = 'PENDING') = (reviewer_id IS NULL)
           AND (result = 'PENDING') = (reviewed_at IS NULL)),
    ADD CONSTRAINT ck_application_review_time
        CHECK (reviewed_at IS NULL OR reviewed_at >= submitted_at);

-- ---------- sync_log ----------
ALTER TABLE sync_log
    ADD CONSTRAINT ck_sync_status
        CHECK (status IN ('RUNNING','SUCCESS','PARTIAL','FAILED')),
    ADD CONSTRAINT ck_sync_finished
        CHECK (finished_at IS NULL OR finished_at >= started_at),
    ADD CONSTRAINT ck_sync_counts
        CHECK (rows_fetched >= 0 AND rows_upserted >= 0 AND rows_skipped >= 0 AND error_count >= 0),
    -- 每一筆取得的資料都必須有去處：寫入、略過（非犬貓）或異常
    ADD CONSTRAINT ck_sync_rows_balance
        CHECK (rows_fetched = rows_upserted + rows_skipped + error_count);

-- ---------- shelter_animal ----------
ALTER TABLE shelter_animal
    ADD CONSTRAINT ck_animal_kind          CHECK (kind IN ('狗','貓')),
    ADD CONSTRAINT ck_animal_sex           CHECK (sex IN ('M','F','N')),
    ADD CONSTRAINT ck_animal_bodytype      CHECK (bodytype IN ('SMALL','MEDIUM','BIG')),
    ADD CONSTRAINT ck_animal_age           CHECK (age IS NULL OR age IN ('CHILD','ADULT')),
    ADD CONSTRAINT ck_animal_sterilization CHECK (sterilization IN ('T','F','N')),
    ADD CONSTRAINT ck_animal_bacterin      CHECK (bacterin IN ('T','F','N')),
    ADD CONSTRAINT ck_animal_status
        CHECK (status IN ('NONE','OPEN','ADOPTED','OTHER','DEAD'));

-- ---------- breed ----------
ALTER TABLE breed
    ADD CONSTRAINT ck_breed_species CHECK (species IN ('DOG','CAT')),
    ADD CONSTRAINT uq_breed_species_name UNIQUE (species, breed_name),
    ADD CONSTRAINT uq_breed_code UNIQUE (breed_code),
    ADD CONSTRAINT ck_breed_code CHECK (breed_code ~ '^[a-z][a-z0-9_]*$');

-- ---------- condition ----------
ALTER TABLE condition
    ADD CONSTRAINT uq_condition_name UNIQUE (condition_name),
    ADD CONSTRAINT uq_condition_code UNIQUE (condition_code),
    ADD CONSTRAINT ck_condition_code CHECK (condition_code ~ '^[a-z][a-z0-9_]*$'),
    -- 「僅轉介獸醫」只能用在健康狀況類別
    ADD CONSTRAINT ck_condition_vet_referral CHECK (NOT vet_referral OR category = 'HEALTH'),
    ADD CONSTRAINT ck_condition_category
        CHECK (category IN ('HEALTH','SPECIAL_NEED','DIET_LIMIT','ALLERGY')),
    ADD CONSTRAINT ck_condition_allergen_group
        CHECK (allergen_group IS NULL OR allergen_group IN
               ('POULTRY','BEEF','PORK','FISH','DAIRY','EGG','WHEAT','SOY','CORN')),
    -- 只有 ALLERGY 類別有過敏原類別
    ADD CONSTRAINT ck_condition_allergy_has_group
        CHECK ((category = 'ALLERGY') = (allergen_group IS NOT NULL));

-- ---------- ingredient ----------
ALTER TABLE ingredient
    ADD CONSTRAINT uq_ingredient_name UNIQUE (ingredient_name);

-- ---------- ingredient_allergen（v4 新）----------
ALTER TABLE ingredient_allergen
    ADD CONSTRAINT ck_ingallergen_group
        CHECK (allergen_group IN ('POULTRY','BEEF','PORK','FISH','DAIRY','EGG','WHEAT','SOY','CORN'));

-- ---------- product ----------
-- model_code 刻意不加 UNIQUE（FHNW 兩項共用、另有 2 項沒有型號）
ALTER TABLE product
    ADD CONSTRAINT uq_product_rc_item_code UNIQUE (rc_item_code),
    ADD CONSTRAINT ck_product_species  CHECK (species IN ('DOG','CAT')),
    ADD CONSTRAINT ck_product_category CHECK (category IN ('DRY','WET','MILK')),
    ADD CONSTRAINT ck_product_age
        CHECK (age_min_month >= 0
           AND (age_max_month IS NULL OR age_max_month >= age_min_month)),
    ADD CONSTRAINT ck_product_neutered_target
        CHECK (neutered_target IN ('ANY','NEUTERED')),
    ADD CONSTRAINT ck_product_environment
        CHECK (environment IN ('ANY','INDOOR')),
    ADD CONSTRAINT ck_product_nutrition
        CHECK ((protein_pct  IS NULL OR protein_pct  BETWEEN 0 AND 100)
           AND (fat_pct      IS NULL OR fat_pct      BETWEEN 0 AND 100)
           AND (fiber_pct    IS NULL OR fiber_pct    BETWEEN 0 AND 100)
           AND (ash_pct      IS NULL OR ash_pct      BETWEEN 0 AND 100)
           AND (moisture_pct IS NULL OR moisture_pct BETWEEN 0 AND 100)
           AND (nfe_pct      IS NULL OR nfe_pct      BETWEEN 0 AND 100)
           AND kcal_per_kg > 0),
    ADD CONSTRAINT ck_product_status
        CHECK (status IN ('ON_SALE','DISCONTINUED'));

-- ---------- product_size / product_benefit / product_pair（v4 新）----------
ALTER TABLE product_size
    ADD CONSTRAINT ck_product_size_value
        CHECK (adult_size IN ('XSMALL','SMALL','MEDIUM','LARGE','GIANT'));

ALTER TABLE product_benefit
    ADD CONSTRAINT ck_benefit_seq CHECK (seq_no >= 1);

ALTER TABLE product_pair
    ADD CONSTRAINT ck_pair_kind CHECK (kind IN ('BEST_MATCH')),
    ADD CONSTRAINT ck_pair_not_self CHECK (product_id <> partner_product_id);

-- ---------- product_ingredient ----------
ALTER TABLE product_ingredient
    ADD CONSTRAINT ck_product_ingredient_seq CHECK (seq_no >= 1),
    ADD CONSTRAINT uq_product_ingredient_seq UNIQUE (product_id, seq_no);

-- ---------- product_package ----------
ALTER TABLE product_package
    ADD CONSTRAINT uq_package_sku UNIQUE (sku),
    ADD CONSTRAINT ck_package_unit  CHECK (unit_weight_g > 0 AND unit_count >= 1),
    -- 空值表示沒有價格；有值時必須大於 0（0 元不是有效價格）
    ADD CONSTRAINT ck_package_price CHECK (list_price IS NULL OR list_price > 0),
    ADD CONSTRAINT ck_package_basis
        CHECK (price_basis IS NULL OR price_basis IN ('PACKAGE','DERIVED_PER_UNIT')),
    -- 價格四個欄位同有同無
    ADD CONSTRAINT ck_package_price_fields
        CHECK ((list_price IS NULL) = (price_basis IS NULL)
           AND (list_price IS NULL) = (price_source IS NULL)
           AND (list_price IS NULL) = (price_observed_at IS NULL)),
    ADD CONSTRAINT ck_package_status CHECK (status IN ('ON_SALE','OFF_SHELF'));

-- ---------- feeding_guide（v4 重新設計）----------
-- 不再以 UNIQUE 限制內容重複：多個維度都是可空區間，NULL 會讓 UNIQUE 失效；
-- 重複檢查改在匯入程式（etl/load_clean.py）做。
ALTER TABLE feeding_guide
    ADD CONSTRAINT ck_guide_no        CHECK (guide_no >= 1),
    ADD CONSTRAINT ck_guide_mode      CHECK (feed_mode IN ('DRY_ONLY','MIXED','WET_ONLY')),
    ADD CONSTRAINT ck_guide_body_cond CHECK (body_condition IN ('IDEAL','OVERWEIGHT','NA')),
    ADD CONSTRAINT ck_guide_activity  CHECK (activity_level IN ('LOW','MEDIUM','HIGH','NA')),
    ADD CONSTRAINT ck_guide_ranges
        CHECK ((body_weight_kg_min IS NULL OR body_weight_kg_min > 0)
           AND (body_weight_kg_max IS NULL OR (body_weight_kg_min IS NOT NULL AND body_weight_kg_max >= body_weight_kg_min))
           AND (expected_adult_weight_kg_min IS NULL OR expected_adult_weight_kg_min > 0)
           AND (expected_adult_weight_kg_max IS NULL OR (expected_adult_weight_kg_min IS NOT NULL AND expected_adult_weight_kg_max >= expected_adult_weight_kg_min))
           AND (age_month_min IS NULL OR age_month_min >= 0)
           AND (age_month_max IS NULL OR (age_month_min IS NOT NULL AND age_month_max >= age_month_min))
           AND (dry_g_min IS NULL OR dry_g_min > 0)
           AND (dry_g_max IS NULL OR (dry_g_min IS NOT NULL AND dry_g_max >= dry_g_min))
           AND (wet_pouch IS NULL OR wet_pouch > 0)),
    -- 餵食方式與份量欄位一致
    ADD CONSTRAINT ck_guide_mode_portion
        CHECK ((feed_mode = 'DRY_ONLY' AND dry_g_min IS NOT NULL AND wet_pouch IS NULL)
            OR (feed_mode = 'WET_ONLY' AND wet_pouch  IS NOT NULL AND dry_g_min IS NULL)
            OR (feed_mode = 'MIXED'    AND dry_g_min  IS NOT NULL AND wet_pouch IS NOT NULL)),
    -- 每一列都必須能被查到：至少一個查表維度非空
    ADD CONSTRAINT ck_guide_has_dimension
        CHECK (body_weight_kg_min IS NOT NULL OR expected_adult_weight_kg_min IS NOT NULL
               OR age_month_min IS NOT NULL);

-- ---------- pet ----------
ALTER TABLE pet
    ADD CONSTRAINT uq_pet_source_animal UNIQUE (source_animal_id),
    ADD CONSTRAINT ck_pet_sex      CHECK (sex IN ('M','F','N')),
    ADD CONSTRAINT ck_pet_neutered CHECK (neutered IN ('T','F','N')),
    ADD CONSTRAINT ck_pet_activity CHECK (activity_level IN ('LOW','MEDIUM','HIGH')),
    ADD CONSTRAINT ck_pet_status   CHECK (status IN ('ACTIVE','DECEASED','DELETED')),
    ADD CONSTRAINT ck_pet_adult_size
        CHECK (adult_size IS NULL OR adult_size IN ('XSMALL','SMALL','MEDIUM','LARGE','GIANT')),
    ADD CONSTRAINT ck_pet_expected_weight
        CHECK (expected_adult_weight_kg IS NULL OR expected_adult_weight_kg > 0),
    ADD CONSTRAINT ck_pet_environment
        CHECK (environment IS NULL OR environment IN ('INDOOR','OUTDOOR')),
    -- 寵物恰好屬於飼主或收容所其中一方
    ADD CONSTRAINT ck_pet_owner_xor_shelter
        CHECK ((owner_id IS NULL) <> (shelter_id IS NULL));

-- ---------- adoption_transfer ----------
ALTER TABLE adoption_transfer
    ADD CONSTRAINT ck_transfer_status
        CHECK (status IN ('PENDING','ACCEPTED','REJECTED','CANCELLED')),
    ADD CONSTRAINT ck_transfer_responded
        CHECK (responded_at IS NULL OR responded_at >= created_at);

-- 同一隻寵物同時最多一筆 PENDING 移轉（部分唯一索引）
CREATE UNIQUE INDEX uq_transfer_one_pending
    ON adoption_transfer (pet_id)
    WHERE status = 'PENDING';

-- ---------- pet_record ----------
ALTER TABLE pet_record
    ADD CONSTRAINT ck_record_weight   CHECK (weight_kg IS NULL OR weight_kg > 0),
    ADD CONSTRAINT ck_record_appetite CHECK (appetite IS NULL OR appetite BETWEEN 1 AND 5),
    ADD CONSTRAINT ck_record_stool    CHECK (stool IS NULL OR stool BETWEEN 1 AND 5),
    ADD CONSTRAINT ck_record_bcs      CHECK (bcs IS NULL OR bcs IN ('UNDER','IDEAL','OVER')),
    ADD CONSTRAINT ck_record_activity
        CHECK (activity IS NULL OR activity IN ('LOW','MEDIUM','HIGH'));

-- ---------- pet_condition ----------
ALTER TABLE pet_condition
    ADD CONSTRAINT ck_pet_condition_status CHECK (status IN ('ACTIVE','RESOLVED'));

-- ---------- diet_record ----------
ALTER TABLE diet_record
    ADD CONSTRAINT ck_diet_food
        CHECK (product_id IS NOT NULL OR food_name IS NOT NULL),
    ADD CONSTRAINT ck_diet_dates
        CHECK (end_date IS NULL OR end_date >= start_date),
    ADD CONSTRAINT ck_diet_grams CHECK (daily_grams > 0);

-- ---------- recommendation ----------
ALTER TABLE recommendation
    ADD CONSTRAINT ck_rec_budget   CHECK (budget IS NULL OR budget > 0),
    ADD CONSTRAINT ck_rec_category
        CHECK (preferred_category IS NULL OR preferred_category IN ('DRY','WET','MILK')),
    ADD CONSTRAINT ck_rec_weight   CHECK (weight_kg_used > 0),
    ADD CONSTRAINT ck_rec_age      CHECK (age_month_used >= 0),
    ADD CONSTRAINT ck_rec_activity CHECK (activity_level_used IN ('LOW','MEDIUM','HIGH')),
    ADD CONSTRAINT ck_rec_neutered CHECK (neutered_used IN ('T','F','N')),
    ADD CONSTRAINT ck_rec_bcs      CHECK (bcs_used IS NULL OR bcs_used IN ('UNDER','IDEAL','OVER')),
    ADD CONSTRAINT ck_rec_adult_size
        CHECK (adult_size_used IS NULL OR adult_size_used IN ('XSMALL','SMALL','MEDIUM','LARGE','GIANT')),
    ADD CONSTRAINT ck_rec_outcome  CHECK (outcome IN ('OK','NO_MATCH','VET_REFERRAL'));

-- ---------- recommendation_item ----------
ALTER TABLE recommendation_item
    ADD CONSTRAINT ck_rec_item_rank  CHECK (rank_no >= 1),
    ADD CONSTRAINT ck_rec_item_grams CHECK (daily_grams > 0),
    ADD CONSTRAINT ck_rec_item_rule  CHECK (rule_code <> ''),
    ADD CONSTRAINT ck_rec_item_basis CHECK (portion_basis IN ('GUIDE','FORMULA')),
    ADD CONSTRAINT uq_rec_item_rank  UNIQUE (rec_id, rank_no);

-- ---------- feedback ----------
ALTER TABLE feedback
    ADD CONSTRAINT ck_feedback_acceptance CHECK (acceptance BETWEEN 1 AND 5);

-- ---------- group_summary ----------
ALTER TABLE group_summary
    ADD CONSTRAINT ck_summary_scope CHECK (scope IN ('SHELTER','HOUSEHOLD')),
    -- 收容所總結只有 shelter_id，家戶總結只有 owner_id
    ADD CONSTRAINT ck_summary_scope_target
        CHECK ((scope = 'SHELTER'   AND shelter_id IS NOT NULL AND owner_id IS NULL)
            OR (scope = 'HOUSEHOLD' AND owner_id IS NOT NULL AND shelter_id IS NULL)),
    ADD CONSTRAINT ck_summary_budget CHECK (budget IS NULL OR budget > 0);

-- ---------- group_summary_pet ----------
ALTER TABLE group_summary_pet
    -- 沒有推薦（待補資料）就不會有採用的產品
    ADD CONSTRAINT ck_gsp_product_needs_rec CHECK (rec_id IS NOT NULL OR product_id IS NULL);
