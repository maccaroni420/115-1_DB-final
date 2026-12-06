-- A1 體重異常變化名單（需要關注的寵物）
-- 目的：找出成年寵物在約 30 天內體重變化超過 ±5% 的個案，分兩級：±5–10%「留意」、超過 ±10%「建議就醫」。
-- 支援的決策：收容所員工／飼主優先帶這些寵物看獸醫、檢查飲食份量；這也是推薦引擎
--             「體重紀錄過時或異常」提醒的資料基礎。
-- 技巧：視窗函式 first_value … RANGE BETWEEN '35 days' PRECEDING AND '25 days' PRECEDING
--       （以時間區間而非筆數找「約 30 天前」的體重）；掃描 pet_record 大表（效能章節主角）。
-- 限制：以資料中最新一筆紀錄的時間為「現在」；未滿 18 個月的寵物可能仍在成長（大型犬），不列入。
--       合成資料的體重是成長曲線＋漂移＋雜訊，異常個案的比例不代表真實情況。
-- 含個別寵物，不提供給管理者統計頁（只在報告與本機分析使用）。
WITH latest AS (
    SELECT max(recorded_at) AS now_ts FROM pet_record
), w AS (
    SELECT r.pet_id, r.recorded_at, r.weight_kg,
           first_value(r.weight_kg) OVER (
               PARTITION BY r.pet_id ORDER BY r.recorded_at
               RANGE BETWEEN INTERVAL '35 days' PRECEDING AND INTERVAL '25 days' PRECEDING
           ) AS kg_30d_ago,
           row_number() OVER (PARTITION BY r.pet_id ORDER BY r.recorded_at DESC) AS rn
      FROM pet_record r, latest
     WHERE r.weight_kg IS NOT NULL
       AND r.recorded_at >= latest.now_ts - INTERVAL '90 days'
)
SELECT w.pet_id,
       b.species,
       CASE WHEN p.shelter_id IS NOT NULL THEN '收容所' ELSE '飼主' END        AS caretaker,
       (date_part('year', age(w.recorded_at, p.birth_date)) * 12
        + date_part('month', age(w.recorded_at, p.birth_date)))::int          AS age_month,
       w.kg_30d_ago,
       w.weight_kg                                                            AS latest_kg,
       round(100 * (w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago, 1)            AS change_pct,
       CASE WHEN abs(w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago > 0.10
            THEN '建議就醫' ELSE '留意' END                                       AS level,
       w.recorded_at::date                                                    AS latest_date,
       count(*) OVER ()                                                       AS flagged_pets
  FROM w
  JOIN pet p   ON p.pet_id = w.pet_id
  JOIN breed b ON b.breed_id = p.breed_id
 WHERE w.rn = 1                                   -- 每隻寵物最新一筆
   AND w.kg_30d_ago IS NOT NULL
   AND p.status = 'ACTIVE'
   AND w.recorded_at >= p.birth_date + INTERVAL '18 months'
   AND abs(w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago > 0.05
 ORDER BY abs(w.weight_kg - w.kg_30d_ago) / w.kg_30d_ago DESC
 LIMIT 50;
