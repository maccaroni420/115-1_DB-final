-- A1 體重異常變化名單（需要關注的寵物）
-- 目的：找出成年寵物在約 30 天內體重變化超過 ±5% 的個案，分兩級：±5–10%「留意」、超過 ±10%「建議就醫」。
-- 支援的決策：收容所員工／飼主優先帶這些寵物看獸醫、檢查飲食份量；這也是推薦引擎
--             「體重紀錄過時或異常」提醒的資料基礎。
-- 技巧：從寵物出發，兩個 LATERAL … ORDER BY … LIMIT 1 分別取「最新體重」與「25–35 天前的第一筆體重」，
--       都走 ix_petrecord_weight 的 index-only scan；count(*) OVER () 在 LIMIT 前算出總數。
--       原本的視窗函式寫法（first_value … RANGE BETWEEN '35 days' PRECEDING …）結果相同但慢約 3.6 倍，
--       比較見 db/perf/results.md 的 E2。
-- 限制：以資料中最新一筆紀錄的時間為「現在」，只看最新紀錄在近 90 天內的寵物；未滿 18 個月的寵物可能仍在
--       成長（大型犬），不列入。合成資料的體重是成長曲線＋漂移＋雜訊，異常個案的比例不代表真實情況。
-- 含個別寵物，不提供給管理者統計頁（只在報告與本機分析使用）。
SELECT p.pet_id,
       b.species,
       CASE WHEN p.shelter_id IS NOT NULL THEN '收容所' ELSE '飼主' END        AS caretaker,
       (date_part('year', age(last.recorded_at, p.birth_date)) * 12
        + date_part('month', age(last.recorded_at, p.birth_date)))::int       AS age_month,
       prev.weight_kg                                                         AS kg_30d_ago,
       last.weight_kg                                                         AS latest_kg,
       round(100 * (last.weight_kg - prev.weight_kg) / prev.weight_kg, 1)     AS change_pct,
       CASE WHEN abs(last.weight_kg - prev.weight_kg) / prev.weight_kg > 0.10
            THEN '建議就醫' ELSE '留意' END                                       AS level,
       last.recorded_at::date                                                 AS latest_date,
       count(*) OVER ()                                                       AS flagged_pets
  FROM pet p
  JOIN breed b ON b.breed_id = p.breed_id
 CROSS JOIN LATERAL (
        SELECT r.recorded_at, r.weight_kg
          FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
         ORDER BY r.recorded_at DESC
         LIMIT 1) last
 CROSS JOIN LATERAL (
        SELECT r.weight_kg
          FROM pet_record r
         WHERE r.pet_id = p.pet_id AND r.weight_kg IS NOT NULL
           AND r.recorded_at BETWEEN last.recorded_at - INTERVAL '35 days'
                                 AND last.recorded_at - INTERVAL '25 days'
         ORDER BY r.recorded_at
         LIMIT 1) prev
 WHERE p.status = 'ACTIVE'
   AND last.recorded_at >= (SELECT max(recorded_at) FROM pet_record) - INTERVAL '90 days'
   AND last.recorded_at >= p.birth_date + INTERVAL '18 months'
   AND abs(last.weight_kg - prev.weight_kg) / prev.weight_kg > 0.05
 ORDER BY abs(last.weight_kg - prev.weight_kg) / prev.weight_kg DESC
 LIMIT 50;
