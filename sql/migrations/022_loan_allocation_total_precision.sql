-- A reconciled allocation can exceed the largest staged payment by one cent.
ALTER TABLE dw.fact_loan_payment_allocation
    ALTER COLUMN total_allocation_original TYPE numeric(19,2);
