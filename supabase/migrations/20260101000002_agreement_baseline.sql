-- When an agreement is modified after payments were made, its schedule covers only the remaining balance.
-- paid_baseline records confirmed payments at the moment the agreement version was created,
-- so overdue detection compares (baseline + instalments due so far) against total confirmed payments.
ALTER TABLE repayment_agreements ADD COLUMN paid_baseline numeric(14,2) NOT NULL DEFAULT 0;
