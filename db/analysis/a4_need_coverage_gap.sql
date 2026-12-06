-- A4 需求缺口：有某健康狀況／過敏的寵物很多，能用的產品卻很少
-- 目的：比較「目前有此狀況的寵物數」與「可供這群寵物使用的上架產品數」。
--   * 一般健康狀況：產品透過 product_condition 標示適用（官網「適用」資料）。
--   * 過敏：沒有過敏原成分、且有成分資料可判斷的上架產品才算可用（與推薦引擎的排除規則一致）。
-- 支援的決策：寵物多、產品少（每項產品對應的寵物數高）的需求 → 回報給供應商的新品需求；
--             需轉介獸醫的狀況另外標示，不應以飼料取代就醫。
-- 技巧：兩個聚合 CTE（需求、供給）＋ LEFT JOIN、相關子查詢 NOT EXISTS 判斷過敏原。
-- 限制：product_condition 只來自官網文字，一般配方沒有標示不代表不適合。
WITH demand AS (
    SELECT pc.condition_id, b.species, count(DISTINCT pc.pet_id) AS pets
      FROM pet_condition pc
      JOIN pet p   ON p.pet_id = pc.pet_id
      JOIN breed b ON b.breed_id = p.breed_id
     WHERE pc.status = 'ACTIVE' AND p.status = 'ACTIVE'
     GROUP BY pc.condition_id, b.species
), supply_condition AS (
    SELECT x.condition_id, pr.species, count(*) AS products
      FROM product_condition x
      JOIN product pr ON pr.product_id = x.product_id
     WHERE pr.status = 'ON_SALE'
     GROUP BY x.condition_id, pr.species
), supply_allergy AS (
    SELECT c.condition_id, pr.species, count(*) AS products
      FROM condition c
      JOIN product pr ON pr.status = 'ON_SALE'
     WHERE c.category = 'ALLERGY'
       AND EXISTS (SELECT 1 FROM product_ingredient pi WHERE pi.product_id = pr.product_id)
       AND NOT EXISTS (SELECT 1
                         FROM product_ingredient pi
                         JOIN ingredient_allergen ia ON ia.ingredient_id = pi.ingredient_id
                        WHERE pi.product_id = pr.product_id
                          AND ia.allergen_group = c.allergen_group)
     GROUP BY c.condition_id, pr.species
)
SELECT c.condition_name, c.category, d.species, d.pets,
       COALESCE(sc.products, sa.products, 0)                                   AS usable_products,
       round(d.pets::numeric / NULLIF(COALESCE(sc.products, sa.products, 0), 0), 1) AS pets_per_product,  -- 沒有可用產品時為空
       c.vet_referral
  FROM demand d
  JOIN condition c             ON c.condition_id = d.condition_id
  LEFT JOIN supply_condition sc ON sc.condition_id = d.condition_id AND sc.species = d.species
  LEFT JOIN supply_allergy sa   ON sa.condition_id = d.condition_id AND sa.species = d.species
 ORDER BY c.vet_referral, COALESCE(sc.products, sa.products, 0) = 0 DESC, pets_per_product DESC NULLS FIRST, d.pets DESC;
