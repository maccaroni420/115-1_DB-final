-- =====================================================================
-- 03_triggers.sql  —  需要查詢其他資料表、無法用 CHECK 表達的規則
-- 違反時一律以 SQLSTATE 23514 (check_violation) 拋出，並帶上 trigger 名稱作為
-- constraint name，後端統一轉成 HTTP 422。
--
-- 狀態連動（移轉 ACCEPTED -> 改 PET 擁有者；申請送出／審核 -> 改 SHELTER /
-- ACCOUNT 狀態）不放在 trigger，而是由後端 service 在同一個交易內完成。
-- =====================================================================

CREATE FUNCTION fn_fail(msg text, rule text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '%', msg USING ERRCODE = 'check_violation', CONSTRAINT = rule;
END $$;

-- ---------------------------------------------------------------------
-- 1. ADOPTION_TRANSFER（發起時檢查）
--    staff_id 是該收容所的 STAFF；收容所為合作夥伴；寵物此刻就在該收容所；
--    adopter_id 是 USER。員工日後調職不應影響舊移轉的狀態更新，因此只在
--    INSERT 或這幾個欄位被修改時檢查。
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_transfer_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_role     account.role%TYPE;
    v_shelter  account.shelter_id%TYPE;
BEGIN
    SELECT role, shelter_id INTO v_role, v_shelter FROM account WHERE account_id = NEW.staff_id;
    IF v_role IS DISTINCT FROM 'STAFF' OR v_shelter IS DISTINCT FROM NEW.shelter_id THEN
        PERFORM fn_fail('發起移轉的帳號必須是該收容所的員工', 'trg_transfer_rules');
    END IF;
    IF (SELECT partner_status FROM shelter WHERE shelter_id = NEW.shelter_id) IS DISTINCT FROM 'APPROVED' THEN
        PERFORM fn_fail('只有合作收容所可以發起檔案移轉', 'trg_transfer_rules');
    END IF;
    IF TG_OP = 'INSERT'
       AND (SELECT shelter_id FROM pet WHERE pet_id = NEW.pet_id) IS DISTINCT FROM NEW.shelter_id THEN
        PERFORM fn_fail('寵物目前不在這間收容所', 'trg_transfer_rules');
    END IF;
    SELECT role INTO v_role FROM account WHERE account_id = NEW.adopter_id;
    IF v_role IS DISTINCT FROM 'USER' THEN
        PERFORM fn_fail('領養人必須是一般使用者帳號', 'trg_transfer_rules');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_transfer_rules
    BEFORE INSERT OR UPDATE OF staff_id, adopter_id, shelter_id, pet_id
    ON adoption_transfer
    FOR EACH ROW EXECUTE FUNCTION fn_transfer_rules();

-- ---------------------------------------------------------------------
-- 2. SHELTER_APPLICATION：申請人是該收容所的 STAFF；審核人（若有）是 ADMIN
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_application_roles() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_role     account.role%TYPE;
    v_shelter  account.shelter_id%TYPE;
BEGIN
    IF TG_OP = 'INSERT' OR NEW.applicant_id IS DISTINCT FROM OLD.applicant_id
       OR NEW.shelter_id IS DISTINCT FROM OLD.shelter_id THEN
        SELECT role, shelter_id INTO v_role, v_shelter FROM account WHERE account_id = NEW.applicant_id;
        IF v_role IS DISTINCT FROM 'STAFF' THEN
            PERFORM fn_fail('合作申請必須由收容所員工帳號提出', 'trg_application_roles');
        END IF;
        IF v_shelter IS DISTINCT FROM NEW.shelter_id THEN
            PERFORM fn_fail('只能為自己任職的收容所提出申請', 'trg_application_roles');
        END IF;
    END IF;
    IF NEW.reviewer_id IS NOT NULL
       AND (TG_OP = 'INSERT' OR NEW.reviewer_id IS DISTINCT FROM OLD.reviewer_id) THEN
        SELECT role INTO v_role FROM account WHERE account_id = NEW.reviewer_id;
        IF v_role IS DISTINCT FROM 'ADMIN' THEN
            PERFORM fn_fail('合作申請必須由管理者帳號審核', 'trg_application_roles');
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_application_roles
    BEFORE INSERT OR UPDATE OF applicant_id, reviewer_id, shelter_id
    ON shelter_application
    FOR EACH ROW EXECUTE FUNCTION fn_application_roles();

-- ---------------------------------------------------------------------
-- 3. PET 建檔（INSERT）：與政府資料動物的對應規則
--    * 員工建檔（shelter_id 非空）且連結政府動物：動物須屬於同一收容所，且收容所為合作夥伴
--    * 使用者匯入（owner_id 非空）且連結政府動物：動物所屬收容所不可是合作夥伴（應走移轉）
--    * 品種的物種須與動物類型一致（狗 → DOG、貓 → CAT）
--    移轉後 owner_id 與 source_animal_id 會同時有值，因此只在建檔時檢查。
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_pet_insert_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_animal_shelter  shelter_animal.shelter_id%TYPE;
    v_kind            shelter_animal.kind%TYPE;
    v_partner         shelter.partner_status%TYPE;
    v_species         breed.species%TYPE;
BEGIN
    IF NEW.source_animal_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT a.shelter_id, a.kind, s.partner_status INTO v_animal_shelter, v_kind, v_partner
      FROM shelter_animal a JOIN shelter s ON s.shelter_id = a.shelter_id
     WHERE a.animal_id = NEW.source_animal_id;
    IF NEW.shelter_id IS NOT NULL
       AND (v_animal_shelter IS DISTINCT FROM NEW.shelter_id OR v_partner IS DISTINCT FROM 'APPROVED') THEN
        PERFORM fn_fail('員工只能為所屬合作收容所的動物建檔', 'trg_pet_insert_rules');
    END IF;
    IF NEW.owner_id IS NOT NULL AND v_partner = 'APPROVED' THEN
        PERFORM fn_fail('合作收容所的動物須由收容所員工發起移轉，不能自行匯入', 'trg_pet_insert_rules');
    END IF;
    SELECT species INTO v_species FROM breed WHERE breed_id = NEW.breed_id;
    -- （plpgsql 的 IF 條件中不能直接寫 CASE ... THEN，因此用 SQL 先算出對應物種）
    IF v_species IS DISTINCT FROM (SELECT m.species FROM (VALUES ('狗', 'DOG'), ('貓', 'CAT')) AS m(kind, species)
                                    WHERE m.kind = v_kind) THEN
        PERFORM fn_fail('品種的物種與動物類型不符', 'trg_pet_insert_rules');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_pet_insert_rules
    BEFORE INSERT ON pet
    FOR EACH ROW EXECUTE FUNCTION fn_pet_insert_rules();

-- 4. PET.adult_size：只有犬可以有值（貓沒有體型分類）
--    【v4 偏離】v4 文件把 expected_adult_weight_kg 也限定為犬，但實際資料裡有 2 項幼貓濕糧
--    （4058 等）的餵食表以「預期成年體重 3／4／5 kg」為欄，限定為犬會讓幼貓永遠查不到表，
--    因此 expected_adult_weight_kg 犬貓皆可填，只有 adult_size 限犬。
--    「預期成年體重須落在 adult_size 的範圍內」刻意不放在資料庫：體型的公斤範圍是版本化的
--    規則參數（rules-v2.json 的 dog_size_kg），放在 trigger 會有兩份真相；改由 service 驗證。
CREATE FUNCTION fn_pet_adult_size() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.adult_size IS NOT NULL
       AND (SELECT species FROM breed WHERE breed_id = NEW.breed_id) IS DISTINCT FROM 'DOG' THEN
        PERFORM fn_fail('只有犬需要填寫成年後體型', 'trg_pet_adult_size');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_pet_adult_size
    BEFORE INSERT OR UPDATE OF adult_size, breed_id ON pet
    FOR EACH ROW EXECUTE FUNCTION fn_pet_adult_size();

-- ---------------------------------------------------------------------
-- 5. PRODUCT_BREED：品種的物種必須與產品的物種相同
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_product_breed_species() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT species FROM product WHERE product_id = NEW.product_id)
       IS DISTINCT FROM (SELECT species FROM breed WHERE breed_id = NEW.breed_id) THEN
        PERFORM fn_fail('產品適用品種的物種必須與產品物種相同', 'trg_product_breed_species');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_product_breed_species
    BEFORE INSERT OR UPDATE ON product_breed
    FOR EACH ROW EXECUTE FUNCTION fn_product_breed_species();

-- 反方向：產品已連結品種時，不可把產品改成另一個物種
CREATE FUNCTION fn_product_species_locked() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM product_breed WHERE product_id = NEW.product_id)
       OR EXISTS (SELECT 1 FROM product_size WHERE product_id = NEW.product_id)
       OR EXISTS (SELECT 1 FROM product_pair
                   WHERE product_id = NEW.product_id OR partner_product_id = NEW.product_id) THEN
        PERFORM fn_fail('產品已設定適用品種／體型／搭配，不可變更物種', 'trg_product_species_locked');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_product_species_locked
    BEFORE UPDATE OF species ON product
    FOR EACH ROW WHEN (NEW.species IS DISTINCT FROM OLD.species)
    EXECUTE FUNCTION fn_product_species_locked();

-- ---------------------------------------------------------------------
-- 6. PRODUCT_CONDITION：不可連到過敏類別或「僅轉介獸醫」的狀況
--    （過敏是用成分「排除」產品；轉介獸醫的狀況不推薦任何飼料，產品也不應標示與其相關）
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_product_condition_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_category  condition.category%TYPE;
    v_referral  condition.vet_referral%TYPE;
BEGIN
    SELECT category, vet_referral INTO v_category, v_referral FROM condition WHERE condition_id = NEW.condition_id;
    IF v_category = 'ALLERGY' THEN
        PERFORM fn_fail('產品適用需求不可為過敏類別的狀況', 'trg_product_condition_rules');
    END IF;
    IF v_referral THEN
        PERFORM fn_fail('產品適用需求不可為需轉介獸醫的狀況', 'trg_product_condition_rules');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_product_condition_rules
    BEFORE INSERT OR UPDATE ON product_condition
    FOR EACH ROW EXECUTE FUNCTION fn_product_condition_rules();

-- 反方向：已被產品引用的狀況不可改成過敏類別或轉介獸醫
CREATE FUNCTION fn_condition_locked() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM product_condition WHERE condition_id = NEW.condition_id) THEN
        PERFORM fn_fail('此狀況已被產品引用，不可改為過敏類別或轉介獸醫', 'trg_condition_locked');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_condition_locked
    BEFORE UPDATE OF category, vet_referral ON condition
    FOR EACH ROW WHEN ((NEW.category = 'ALLERGY' AND OLD.category <> 'ALLERGY')
                       OR (NEW.vet_referral AND NOT OLD.vet_referral))
    EXECUTE FUNCTION fn_condition_locked();

-- ---------------------------------------------------------------------
-- 7. RECOMMENDATION：發起人必須是寵物當下的管理者
--    （所屬收容所的 STAFF，或寵物的飼主）
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_recommendation_requester() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_owner    pet.owner_id%TYPE;
    v_shelter  pet.shelter_id%TYPE;
BEGIN
    SELECT owner_id, shelter_id INTO v_owner, v_shelter FROM pet WHERE pet_id = NEW.pet_id;
    IF NEW.requested_by IS DISTINCT FROM v_owner
       AND NOT EXISTS (SELECT 1 FROM account
                        WHERE account_id = NEW.requested_by AND role = 'STAFF' AND shelter_id = v_shelter) THEN
        PERFORM fn_fail('只有寵物的飼主或照顧中收容所的員工可以發起推薦', 'trg_recommendation_requester');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_recommendation_requester
    BEFORE INSERT ON recommendation
    FOR EACH ROW EXECUTE FUNCTION fn_recommendation_requester();

-- 8. RECOMMENDATION_ITEM：推薦的產品物種必須與寵物物種相同
CREATE FUNCTION fn_rec_item_species() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT p.species FROM product p WHERE p.product_id = NEW.product_id)
       IS DISTINCT FROM (SELECT b.species FROM recommendation r
                           JOIN pet pt ON pt.pet_id = r.pet_id
                           JOIN breed b ON b.breed_id = pt.breed_id
                          WHERE r.rec_id = NEW.rec_id) THEN
        PERFORM fn_fail('推薦的產品物種必須與寵物相同', 'trg_rec_item_species');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_rec_item_species
    BEFORE INSERT OR UPDATE ON recommendation_item
    FOR EACH ROW EXECUTE FUNCTION fn_rec_item_species();

-- 9. outcome 與推薦項目一致：OK 至少一筆項目，NO_MATCH／VET_REFERRAL 沒有項目。
--    推薦與其項目在同一個交易中分多個 INSERT 寫入，所以用「延遲到 COMMIT 才檢查」
--    的 constraint trigger。
CREATE FUNCTION fn_rec_outcome_items() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_rec_id   bigint := CASE WHEN TG_TABLE_NAME = 'recommendation' THEN NEW.rec_id
                              ELSE COALESCE(NEW.rec_id, OLD.rec_id) END;
    v_outcome  recommendation.outcome%TYPE;
    v_items    int;
BEGIN
    SELECT outcome INTO v_outcome FROM recommendation WHERE rec_id = v_rec_id;
    IF v_outcome IS NULL THEN  -- 推薦本身已被刪除（CASCADE）
        RETURN NULL;
    END IF;
    SELECT count(*) INTO v_items FROM recommendation_item WHERE rec_id = v_rec_id;
    IF (v_outcome = 'OK') <> (v_items > 0) THEN
        PERFORM fn_fail(format('推薦結果 %s 與推薦項目數 %s 不一致', v_outcome, v_items), 'trg_rec_outcome_items');
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER trg_rec_outcome_items
    AFTER INSERT OR UPDATE OF outcome ON recommendation
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_rec_outcome_items();

CREATE CONSTRAINT TRIGGER trg_rec_item_outcome
    AFTER INSERT OR DELETE ON recommendation_item
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_rec_outcome_items();

-- ---------------------------------------------------------------------
-- 10. GROUP_SUMMARY：收容所總結由該所員工發起；家戶總結由飼主本人發起
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_summary_requester() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.scope = 'SHELTER' AND NOT EXISTS (
           SELECT 1 FROM account
            WHERE account_id = NEW.requested_by AND role = 'STAFF' AND shelter_id = NEW.shelter_id) THEN
        PERFORM fn_fail('收容所總結必須由該收容所的員工發起', 'trg_summary_requester');
    END IF;
    IF NEW.scope = 'HOUSEHOLD' AND NEW.requested_by IS DISTINCT FROM NEW.owner_id THEN
        PERFORM fn_fail('家戶總結必須由飼主本人發起', 'trg_summary_requester');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_summary_requester
    BEFORE INSERT ON group_summary
    FOR EACH ROW EXECUTE FUNCTION fn_summary_requester();

-- 11. GROUP_SUMMARY_PET：寵物在總結產生當下屬於該範圍；採用的推薦是這隻寵物的
CREATE FUNCTION fn_summary_pet_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_scope    group_summary.scope%TYPE;
    v_shelter  group_summary.shelter_id%TYPE;
    v_owner    group_summary.owner_id%TYPE;
BEGIN
    SELECT scope, shelter_id, owner_id INTO v_scope, v_shelter, v_owner
      FROM group_summary WHERE summary_id = NEW.summary_id;
    IF NOT EXISTS (SELECT 1 FROM pet p
                    WHERE p.pet_id = NEW.pet_id
                      AND ((v_scope = 'SHELTER' AND p.shelter_id = v_shelter)
                        OR (v_scope = 'HOUSEHOLD' AND p.owner_id = v_owner))) THEN
        PERFORM fn_fail('寵物不屬於這份總結的範圍', 'trg_summary_pet_rules');
    END IF;
    IF NEW.rec_id IS NOT NULL
       AND (SELECT pet_id FROM recommendation WHERE rec_id = NEW.rec_id) IS DISTINCT FROM NEW.pet_id THEN
        PERFORM fn_fail('採用的推薦必須是這隻寵物的推薦', 'trg_summary_pet_rules');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_summary_pet_rules
    BEFORE INSERT ON group_summary_pet
    FOR EACH ROW EXECUTE FUNCTION fn_summary_pet_rules();

-- ---------------------------------------------------------------------
-- 12.【v4 新】PRODUCT_SIZE：只有犬產品有體型分類
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_product_size_species() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT species FROM product WHERE product_id = NEW.product_id) IS DISTINCT FROM 'DOG' THEN
        PERFORM fn_fail('只有犬產品可以設定適用體型', 'trg_product_size_species');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_product_size_species
    BEFORE INSERT OR UPDATE ON product_size
    FOR EACH ROW EXECUTE FUNCTION fn_product_size_species();

-- ---------------------------------------------------------------------
-- 13.【v4 新】PRODUCT_PAIR：兩項產品物種相同、種類不同（乾糧搭配濕糧）
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_product_pair_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    a record;
    b record;
BEGIN
    SELECT species, category INTO a FROM product WHERE product_id = NEW.product_id;
    SELECT species, category INTO b FROM product WHERE product_id = NEW.partner_product_id;
    IF a.species IS DISTINCT FROM b.species THEN
        PERFORM fn_fail('搭配的兩項產品物種必須相同', 'trg_product_pair_rules');
    END IF;
    IF a.category IS NOT DISTINCT FROM b.category THEN
        PERFORM fn_fail('搭配的兩項產品種類必須不同（乾糧搭配濕糧）', 'trg_product_pair_rules');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_product_pair_rules
    BEFORE INSERT OR UPDATE ON product_pair
    FOR EACH ROW EXECUTE FUNCTION fn_product_pair_rules();
