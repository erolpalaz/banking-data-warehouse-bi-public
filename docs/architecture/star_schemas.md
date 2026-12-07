# Analytical Star Schemas

## 1. Deposit and balance star

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ACCOUNT_BALANCE_DAILY : dates
    DIM_CUSTOMER ||--o{ FACT_ACCOUNT_BALANCE_DAILY : owns
    DIM_ACCOUNT ||--o{ FACT_ACCOUNT_BALANCE_DAILY : identifies
    DIM_PRODUCT ||--o{ FACT_ACCOUNT_BALANCE_DAILY : classifies
    DIM_BRANCH ||--o{ FACT_ACCOUNT_BALANCE_DAILY : services
    DIM_CURRENCY ||--o{ FACT_ACCOUNT_BALANCE_DAILY : denominates
```

Bu yıldız; toplam mevduat, aylık mevduat büyümesi ve şube/ürün/segment kırılımlarını üretir. Bakiye farklı tarihler boyunca toplanmaz.

## 2. Transaction and channel star

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_TRANSACTION : dates
    DIM_CUSTOMER ||--o{ FACT_TRANSACTION : initiates
    DIM_ACCOUNT ||--o{ FACT_TRANSACTION : records
    DIM_PRODUCT ||--o{ FACT_TRANSACTION : classifies
    DIM_BRANCH ||--o{ FACT_TRANSACTION : services
    DIM_CHANNEL ||--o{ FACT_TRANSACTION : originates
    DIM_CURRENCY ||--o{ FACT_TRANSACTION : denominates
    DIM_TRANSACTION_TYPE ||--o{ FACT_TRANSACTION : describes
```

Bu yıldız; işlem adedi/tutarı, aktif müşteri ve dijital kanal payını üretir. Başarısız, iptal ve reversal işlemlerinin KPI uygunluğu fact ve işlem türü kurallarıyla kontrol edilir.

## 3. Loan portfolio star

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_LOAN_SNAPSHOT_MONTHLY : snapshots
    DIM_CUSTOMER ||--o{ FACT_LOAN_SNAPSHOT_MONTHLY : borrows
    DIM_LOAN ||--o{ FACT_LOAN_SNAPSHOT_MONTHLY : identifies
    DIM_PRODUCT ||--o{ FACT_LOAN_SNAPSHOT_MONTHLY : classifies
    DIM_BRANCH ||--o{ FACT_LOAN_SNAPSHOT_MONTHLY : services
    DIM_CURRENCY ||--o{ FACT_LOAN_SNAPSHOT_MONTHLY : denominates
```

Bu yıldız; brüt kredi bakiyesi, PAR30, NPL ve gecikme bandı dağılımını üretir. Oranlar fact'te toplanmaz; bakiye pay ve paydasından hesaplanır.

## 4. Loan collection star

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : dates
    DIM_CUSTOMER ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : pays
    DIM_LOAN ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : receives
    DIM_PRODUCT ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : classifies
    DIM_BRANCH ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : services
    DIM_CHANNEL ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : originates
    DIM_CURRENCY ||--o{ FACT_LOAN_PAYMENT_ALLOCATION : denominates
```

Bu yıldız, birinci projede tahsilat mutabakatını destekler; dördüncü projede recovery ve LGD analizine genişletilecektir.

## 5. Governance and external context stars

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_FX_RATE_DAILY : dates
    DIM_CURRENCY ||--o{ FACT_FX_RATE_DAILY : prices
    DIM_DATE ||--o{ FACT_EXTERNAL_INDICATOR_OBSERVATION : observes
    DIM_INDICATOR ||--o{ FACT_EXTERNAL_INDICATOR_OBSERVATION : defines
    DIM_DATE ||--o{ FACT_DATA_QUALITY_RESULT : runs
    DIM_DQ_RULE ||--o{ FACT_DATA_QUALITY_RESULT : evaluates
```

Bu yıldızlar TRY dönüşümünü, sektör bağlamını ve veri kalite yayın kapısını destekler.

## Power BI ilişki standardı

- Dimension → fact ilişkileri bire-çok ve tek yönlü filtreleme kullanır.
- Fact-to-fact doğrudan ilişki kurulmaz.
- Many-to-many ilişki ancak açık bridge gereksinimi oluşursa eklenir.
- Power BI Auto Date/Time kullanılmaz; bütün zaman analizleri `dim_date` üzerinden yapılır.
- DAX oranları fact kolonlarını toplamak yerine pay ve payda measure'larından hesaplanır.
