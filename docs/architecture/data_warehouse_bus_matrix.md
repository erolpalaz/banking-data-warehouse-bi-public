# Data Warehouse Bus Matrix

Bus matrix, fact süreçlerinin hangi ortak dimension'ları kullandığını gösterir. Aynı `dim_customer`, `dim_product`, `dim_branch` ve `dim_date` tanımlarının farklı fact'lerde kullanılması projeler arasında tutarlı analiz sağlar.

| Business process / Fact | Date | Customer | Account | Loan | Product | Branch | Channel | Currency | Transaction Type | DQ Rule | Indicator |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Daily account balance | X | X | X |  | X | X |  | X |  |  |  |
| Financial transaction | X | X | X |  | X | X | X | X | X |  |  |
| Monthly loan snapshot | X | X |  | X | X | X |  | X |  |  |  |
| Loan payment allocation | X | X | X* | X | X | X | X | X | X* |  |  |
| Daily FX rate | X |  |  |  |  |  |  | X |  |  |  |
| External indicator observation | X |  |  |  |  |  |  |  |  |  | X |
| Data-quality result | X |  |  |  |  |  |  |  |  | X |  |

`X*` ilişki yalnızca ilgili ödeme senaryosunda bulunur; bulunmadığında `Not Applicable (-1)` üyesi kullanılır.

## Conformed dimension ilkeleri

- `dim_date` bütün fact'lerde aynı takvim tanımlarını kullanır.
- `dim_customer` segment tarihçesini tüm müşteri bağlantılı fact'lerde aynı biçimde taşır.
- `dim_product`, mevduat ve kredi ürünlerini ortak üst hiyerarşi altında sınıflandırır; ürün domain'i attribute olarak ayrılır.
- `dim_branch`, hesap ve kredi servis şubesi analizini ortak bölge yapısında sunar.
- `dim_currency`, hem kaynak para birimi hem TRY dönüşüm kontrolleri için ortaktır.
- Fact'ler bir dimension'ın yerel kopyasını oluşturamaz; ortak dimension'a bağlanır.

## Sonraki projelere katkı

- Kredi karar projesi `dim_customer`, `dim_product`, `dim_branch` ve `dim_date` tanımlarını yeniden kullanacaktır.
- Fraud projesi `dim_customer`, `dim_account`, `dim_channel`, `dim_transaction_type` ve `fact_transaction` omurgasını genişletecektir.
- NPL/recovery projesi `dim_loan`, `fact_loan_snapshot_monthly` ve `fact_loan_payment_allocation` yapılarını kullanacaktır.

Bu nedenle bus matrix yalnızca ilk dashboard için değil, beş projelik portföyün ortak veri dili için tasarlanmıştır.
