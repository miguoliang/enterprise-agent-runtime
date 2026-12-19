# VND-ONB-03 供应商入驻与主数据

文档编号：VND-ONB-03

供应商必须完成：营业执照核验、银行账户验证、信息安全问卷、反贿赂承诺。入驻完成后由主数据岗写入 ERP 供应商主数据，状态为 `qualified`。

Lenovo 授权总代已完成入驻，供应商编码 `VND-LENOVO-01`，可用于 POL-PROC-004 范围内的终端采购。

未入驻供应商不得出现在 `erp.create_po` 的 vendor 字段中。
