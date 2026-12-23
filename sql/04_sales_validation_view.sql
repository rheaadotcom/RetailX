
CREATE OR REPLACE VIEW vw_sales_validation AS

WITH extracted AS (
    SELECT
        r.raw_id,
        r.file_id,
        r.source_row,
        TRIM(j.transaction_id) AS transaction_id,
        TO_TIMESTAMP(
            j.transaction_ts DEFAULT NULL ON CONVERSION ERROR,
            'FXYYYY-MM-DD HH24:MI:SS'
        ) AS transaction_ts,
        TRIM(j.store_id) AS store_id,
        TRIM(j.customer_id) AS customer_id,
        TRIM(j.product_id) AS product_id,
        j.quantity,
        j.unit_price,
        j.discount_pct,
        TRIM(j.payment_method) AS payment_method,
        TRIM(j.channel) AS channel,
        j.gross_amount,
        j.net_amount

    FROM raw_sales r,
    JSON_TABLE(
        r.raw_payload,
        '$' NULL ON ERROR
        COLUMNS (
            transaction_id VARCHAR2(4000) PATH '$.transaction_id',
            transaction_ts VARCHAR2(100) PATH '$.transaction_ts',
            store_id VARCHAR2(4000) PATH '$.store_id',
            customer_id VARCHAR2(4000) PATH '$.customer_id',
            product_id VARCHAR2(4000) PATH '$.product_id',
            quantity NUMBER PATH '$.quantity',
            unit_price NUMBER PATH '$.unit_price',
            discount_pct NUMBER PATH '$.discount_pct',
            payment_method VARCHAR2(4000) PATH '$.payment_method',
            channel VARCHAR2(4000) PATH '$.channel',
            gross_amount NUMBER PATH '$.gross_amount',
            net_amount NUMBER PATH '$.net_amount'
        )
    ) j
),

validated AS (
    SELECT e.*,

        CASE
            WHEN transaction_id IS NULL
                THEN 'MISSING_TRANSACTION_ID'

            WHEN LENGTHB(transaction_id) > 100
                THEN 'INVALID_TRANSACTION_ID'

            WHEN transaction_ts IS NULL
                THEN 'INVALID_TIMESTAMP'

            WHEN quantity IS NULL
                OR quantity <= 0
                OR quantity != TRUNC(quantity)
                OR quantity >= 10000000000
                THEN 'INVALID_QUANTITY'

            WHEN unit_price IS NULL
                OR unit_price < 0
                OR unit_price >= 100000000000000
                THEN 'INVALID_PRICE'

            WHEN discount_pct IS NULL
                OR discount_pct NOT BETWEEN 0 AND 1
                THEN 'INVALID_DISCOUNT'

            WHEN NOT EXISTS (
                SELECT 1 FROM silver_products p
                WHERE p.product_id = e.product_id
            )
                THEN 'UNKNOWN_PRODUCT'

            WHEN NOT EXISTS (
                SELECT 1 FROM silver_stores s
                WHERE s.store_id = e.store_id
            )
                THEN 'UNKNOWN_STORE'

            WHEN customer_id IS NOT NULL
                AND NOT EXISTS (
                    SELECT 1 FROM silver_customers c
                    WHERE c.customer_id = e.customer_id
                )
                THEN 'UNKNOWN_CUSTOMER'

            WHEN payment_method IS NULL
                OR LENGTHB(payment_method) > 50
                THEN 'INVALID_PAYMENT'

            WHEN channel IS NULL
                OR LENGTHB(channel) > 50
                THEN 'INVALID_CHANNEL'

            WHEN gross_amount IS NULL
                OR gross_amount < 0
                OR gross_amount >= 10000000000000000
                OR ABS(
                    gross_amount -
                    ROUND(quantity * unit_price, 2)
                ) > 0.01
                THEN 'GROSS_MISMATCH'

            WHEN net_amount IS NULL
                OR net_amount < 0
                OR net_amount >= 10000000000000000
                OR ABS(
                    net_amount -
                    ROUND(
                        quantity * unit_price *
                        (1 - discount_pct), 2
                    )
                ) > 0.01
                THEN 'NET_MISMATCH'

            ELSE NULL

        END AS validation_error

    FROM extracted e
),

ranked AS (
    SELECT v.*,

        ROW_NUMBER() OVER (
            PARTITION BY transaction_id
            ORDER BY
                CASE
                    WHEN validation_error IS NULL THEN 0
                    ELSE 1
                END,
                raw_id
        ) AS duplicate_rank

    FROM validated v
)

SELECT ranked.*,

    CASE
        WHEN validation_error IS NOT NULL
            THEN validation_error

        WHEN duplicate_rank > 1
            THEN 'DUPLICATE_TRANSACTION'

        ELSE NULL

    END AS rejection_reason

FROM ranked
