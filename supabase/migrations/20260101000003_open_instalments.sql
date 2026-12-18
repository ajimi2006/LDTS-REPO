-- Scheduled instalments not yet covered by confirmed payments (oldest instalments are settled first).
-- Used for upcoming-repayment lists and reminders so already-paid instalments are never shown.
CREATE VIEW open_instalments AS
SELECT x.id, x.business_id, x.debt_id, x.customer_id, x.seq, x.due_date, x.amount,
       LEAST(x.amount, x.cum - x.paid_after)::numeric(14,2) AS remaining
FROM (
  SELECT s.id, s.business_id, s.debt_id, d.customer_id, s.seq, s.due_date, s.amount,
         sum(s.amount) OVER (PARTITION BY s.agreement_id ORDER BY s.seq) AS cum,
         GREATEST(0, b.confirmed_paid - ra.paid_baseline) AS paid_after
  FROM scheduled_repayments s
  JOIN repayment_agreements ra ON ra.id = s.agreement_id AND ra.is_current
  JOIN debts d ON d.id = s.debt_id
  JOIN debt_balances b ON b.debt_id = d.id
  WHERE d.status IN ('unpaid','partially_paid','overdue')
) x
WHERE x.cum - x.paid_after > 0;
