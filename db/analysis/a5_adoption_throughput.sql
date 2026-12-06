-- A5 各收容所的送養成效
-- 目的：每間合作收容所發起的移轉數、接受率、從發起到領養人接受的天數中位數，以及最近 90 天的接受數。
-- 支援的決策：接受率低或等待久的收容所 → 檢查送養流程（例如領養人是否已註冊、是否被提醒）；
--             作為合作收容所年度成效報告。
-- 技巧：FILTER 聚合、percentile_cont(0.5) WITHIN GROUP 中位數、NULLIF 避免除以零。
-- 限制：以資料中最新一筆移轉時間為「現在」；合成資料的回覆時間是隨機分布。
WITH latest AS (
    SELECT max(created_at) AS now_ts FROM adoption_transfer
)
SELECT s.shelter_name,
       count(*)                                         AS transfers,
       count(*) FILTER (WHERE t.status = 'ACCEPTED')    AS accepted,
       count(*) FILTER (WHERE t.status = 'REJECTED')    AS rejected,
       count(*) FILTER (WHERE t.status = 'CANCELLED')   AS cancelled,
       count(*) FILTER (WHERE t.status = 'PENDING')     AS pending,
       round(100.0 * count(*) FILTER (WHERE t.status = 'ACCEPTED')
             / NULLIF(count(*) FILTER (WHERE t.status <> 'PENDING'), 0), 1) AS accept_rate_pct,
       round((percentile_cont(0.5) WITHIN GROUP (
                 ORDER BY extract(epoch FROM t.responded_at - t.created_at) / 86400)
              FILTER (WHERE t.status = 'ACCEPTED'))::numeric, 1)            AS median_days_to_accept,
       count(*) FILTER (WHERE t.status = 'ACCEPTED'
                          AND t.responded_at >= latest.now_ts - INTERVAL '90 days') AS accepted_last_90d
  FROM adoption_transfer t
  JOIN shelter s ON s.shelter_id = t.shelter_id
 CROSS JOIN latest
 GROUP BY s.shelter_name
 ORDER BY accepted DESC;
