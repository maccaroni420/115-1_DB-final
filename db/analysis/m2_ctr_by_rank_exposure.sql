-- M2 的 PostgreSQL 部分：各名次的推薦曝光數
-- 目的：計算 since 到 until 之間產生的推薦，每個名次各有幾個推薦項目（＝曝光數），作為點擊率的分母。
-- 參數：since、until（timestamptz）。由後端以 M2 點擊事件的最早／最晚時間代入；
--       在 psql 手動執行時請把兩個參數換成時間字串。
SELECT i.rank_no, count(*) AS exposures
  FROM recommendation r
  JOIN recommendation_item i ON i.rec_id = r.rec_id
 WHERE r.rec_time >= %(since)s
   AND r.rec_time <= %(until)s
 GROUP BY i.rank_no
 ORDER BY i.rank_no;
