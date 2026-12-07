# 数据结构

<!-- harness-status: pending -->

使用数据库时，从真实迁移、DDL 或模型生成此页，记录源文件、生成命令与生成结果。在仓库根目录运行下方命令，将输出的注释放入本页正文，每个输入一条。检查器计算 SHA-256 前会将 CRLF 统一为 LF，便于不同平台复核。生成器还应检测新增的输入文件。

```text
python tools/check_harness.py --fingerprint path/to/schema.sql
```

无数据库时记录适用性和依据。尚处于设计阶段时，区分已确定的数据需求和实际存在的 schema。
