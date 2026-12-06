-- A2 各健康狀況下的產品接受度排名
-- 目的：同樣有某個健康狀況（例：腸胃敏感）的寵物，哪些產品的回饋接受度最高；
--       並與該產品在同物種全體寵物的平均比較（lift），看出「對這群寵物特別合適」的產品。
-- 支援的決策：推薦引擎的評分權重調整依據；給供應商「哪些族群喜歡哪些產品」的回饋。
-- 技巧：多表 JOIN、HAVING 樣本數門檻、RANK() OVER (PARTITION BY 健康狀況, 物種)。
-- 限制：pet_condition 沒有「改善日期」，以開始日期在回饋之前近似「回饋當時有此狀況」；
--       合成資料的接受度是「產品潛在品質＋符合需求加分＋雜訊」，結論只能示範方法。
WITH fc AS (
    SELECT pc.condition_id, b.species, f.product_id, f.acceptance
      FROM feedback f
      JOIN pet p            ON p.pet_id = f.pet_id
      JOIN breed b          ON b.breed_id = p.breed_id
      JOIN pet_condition pc ON pc.pet_id = f.pet_id
                           AND (pc.since_date IS NULL OR pc.since_date <= f.feedback_date)
), overall AS (
    SELECT b.species, f.product_id, avg(f.acceptance) AS avg_all
      FROM feedback f
      JOIN pet p   ON p.pet_id = f.pet_id
      JOIN breed b ON b.breed_id = p.breed_id
     GROUP BY b.species, f.product_id
), ranked AS (
    SELECT fc.condition_id, fc.species, fc.product_id,
           count(*)             AS feedbacks,
           avg(fc.acceptance)   AS avg_acceptance,
           RANK() OVER (PARTITION BY fc.condition_id, fc.species
                        ORDER BY avg(fc.acceptance) DESC) AS rank_no
      FROM fc
     GROUP BY fc.condition_id, fc.species, fc.product_id
    HAVING count(*) >= 30
)
SELECT c.condition_name, r.species, r.rank_no, pr.product_name, r.feedbacks,
       round(r.avg_acceptance, 2)                AS avg_acceptance,
       round(o.avg_all, 2)                       AS avg_all_pets,
       round(r.avg_acceptance - o.avg_all, 2)    AS lift
  FROM ranked r
  JOIN condition c ON c.condition_id = r.condition_id
  JOIN product pr  ON pr.product_id = r.product_id
  JOIN overall o   ON o.species = r.species AND o.product_id = r.product_id
 WHERE r.rank_no <= 3
 ORDER BY c.condition_name, r.species, r.rank_no;
