-- Preserve zero-amount events accepted by TRX-005, including non-financial events.
ALTER TABLE dw.fact_transaction
    DROP CONSTRAINT fact_transaction_amount_original_check,
    ADD CHECK (amount_original >= 0 AND amount_original < 10000000000000000);
