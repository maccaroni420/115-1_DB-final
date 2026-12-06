-- A6 哪些產品最常只能用熱量公式估算份量
-- 目的：推薦項目的份量依據有兩種：依官網餵食表（GUIDE）或熱量公式估算（FORMULA，例如寵物體重超出餵食表範圍、
--       或產品沒有對應的餵食表格）。統計每項產品被推薦時落到 FORMULA 的比例。
-- 支援的決策：FORMULA 比例高的產品 → 優先向供應商索取完整餵食表（或請獸醫審閱公式估算）；
--             也是報告中「份量可信度」的量化說明。
-- 技巧：FILTER 聚合、EXISTS 檢查是否有「引擎可用」的餵食表（乾糧看 DRY_ONLY 列、濕糧看 WET_ONLY 列；
--       乾濕混餵 MIXED 表 v1 不使用）、HAVING 樣本數門檻。
-- 限制：比例受推薦對象的體重分布影響（合成資料的體重依品種與成長曲線產生）。
--       「有可用餵食表」仍 100% 公式時，多半是表格只涵蓋部分月齡或體重，或寵物缺預期成年體重。
SELECT pr.product_name, pr.species, pr.category,
       EXISTS (SELECT 1 FROM feeding_guide g
                WHERE g.product_id = pr.product_id
                  AND g.feed_mode = CASE WHEN pr.category = 'WET' THEN 'WET_ONLY' ELSE 'DRY_ONLY' END
              ) AS has_feeding_guide,
       count(*)                                                 AS recommended_items,
       count(*) FILTER (WHERE ri.portion_basis = 'FORMULA')      AS formula_items,
       round(100.0 * count(*) FILTER (WHERE ri.portion_basis = 'FORMULA') / count(*), 1) AS formula_pct
  FROM recommendation_item ri
  JOIN product pr ON pr.product_id = ri.product_id
 GROUP BY pr.product_id, pr.product_name, pr.species, pr.category
HAVING count(*) >= 50
 ORDER BY formula_pct DESC, recommended_items DESC
 LIMIT 20;
