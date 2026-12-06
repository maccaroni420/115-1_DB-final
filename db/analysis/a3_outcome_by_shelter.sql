-- A3 各收容所的推薦結果分布（可推薦／轉介獸醫／無合適產品）
-- 目的：收容所員工發起的推薦中，「轉介獸醫」與「無合適產品」的比例，並與飼主發起的整體比例對照。
-- 支援的決策：無合適產品比例高的收容所 → 提醒補齊寵物資料（體重、體型）或向供應商反映缺口；
--             轉介獸醫比例高 → 合作獸醫資源的優先投放對象。
-- 技巧：聚合 FILTER 子句、UNION ALL 加上對照列、HAVING 樣本數門檻。
-- 限制：合成資料中健康狀況依盛行率隨機指派，收容所之間的差異主要來自抽樣。
WITH by_shelter AS (
    SELECT s.shelter_name AS requester_group,
           count(*)                                          AS recommendations,
           count(*) FILTER (WHERE r.outcome = 'OK')           AS ok,
           count(*) FILTER (WHERE r.outcome = 'VET_REFERRAL') AS vet_referral,
           count(*) FILTER (WHERE r.outcome = 'NO_MATCH')     AS no_match
      FROM recommendation r
      JOIN account a ON a.account_id = r.requested_by
      JOIN shelter s ON s.shelter_id = a.shelter_id
     WHERE a.role = 'STAFF'
     GROUP BY s.shelter_name
    HAVING count(*) >= 20
), owners AS (
    SELECT '（對照）飼主發起，全體' AS requester_group,
           count(*),
           count(*) FILTER (WHERE r.outcome = 'OK'),
           count(*) FILTER (WHERE r.outcome = 'VET_REFERRAL'),
           count(*) FILTER (WHERE r.outcome = 'NO_MATCH')
      FROM recommendation r
      JOIN account a ON a.account_id = r.requested_by
     WHERE a.role = 'USER'
)
SELECT requester_group, recommendations, ok, vet_referral, no_match,
       round(100.0 * vet_referral / recommendations, 1) AS vet_referral_pct,
       round(100.0 * no_match / recommendations, 1)     AS no_match_pct
  FROM (SELECT * FROM by_shelter UNION ALL SELECT * FROM owners) x
 ORDER BY requester_group LIKE '（對照）%', no_match_pct DESC, recommendations DESC;
