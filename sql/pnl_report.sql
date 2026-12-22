-- Одна строка на продажу. FIFO уже рассчитан по всей истории.
-- Две связи 1:N агрегируются отдельно, чтобы партии и расходы не дублировали суммы.
WITH period_sales AS (
    SELECT * FROM sales WHERE op_date BETWEEN :date_from AND :date_to
), fifo AS (
    SELECT a.sale_id, SUM(a.cost) AS allocated_cost,
           SUM(CASE WHEN a.receipt_id IS NULL THEN a.qty ELSE 0 END) AS shortage
    FROM fifo_allocations a JOIN period_sales s ON s.id = a.sale_id
    GROUP BY a.sale_id
), fees AS (
    SELECT e.sale_id, SUM(e.amount) AS expenses,
           SUM(CASE WHEN e.kind = 'commission' THEN e.amount ELSE 0 END) AS commission,
           SUM(CASE WHEN e.kind = 'logistics' THEN e.amount ELSE 0 END) AS logistics,
           SUM(CASE WHEN e.kind = 'ads' THEN e.amount ELSE 0 END) AS ads
    FROM expenses e JOIN period_sales s ON s.id = e.sale_id
    GROUP BY e.sale_id
)
SELECT s.id, s.op_date, s.product_id, p.name AS product, s.marketplace_id,
       m.code AS market_code, m.name AS marketplace,
       s.qty, s.unit_price, s.source, s.external_id, s.qty * s.unit_price AS revenue,
       COALESCE(f.allocated_cost, 0) AS allocated_cost,
       COALESCE(f.shortage, s.qty) AS shortage,
       COALESCE(e.expenses, 0) AS expenses,
       COALESCE(e.commission, 0) AS commission,
       COALESCE(e.logistics, 0) AS logistics,
       COALESCE(e.ads, 0) AS ads
FROM period_sales s
JOIN products p ON p.id = s.product_id
JOIN marketplaces m ON m.id = s.marketplace_id
LEFT JOIN fifo f ON f.sale_id = s.id
LEFT JOIN fees e ON e.sale_id = s.id
ORDER BY s.op_date, s.id;
