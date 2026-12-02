| 场景 | SPOKE 配置 | connected | summary | static | SITE-R2 网段 | HUB 链路断时经 SPOKE 中转 | 邻居 detail | 抑制查询 | 与预期 |
|---|---|---|---|---|---|---|---|---|---|
| S0 | `(无)` | ✅ | ✅ | ✅ | ✅ | ✅ | — | — | 一致 |
| S1 | `eigrp stub` | ✅ | ✅ | — | — | — | CONNECTED SUMMARY | ✅ | 一致 |
| S2 | `eigrp stub connected` | ✅ | — | — | — | — | CONNECTED | ✅ | 一致 |
| S3 | `eigrp stub connected static` | ✅ | — | ✅ | — | — | CONNECTED STATIC | ✅ | 一致 |
| S4 | `eigrp stub receive-only` | — | — | — | — | — | RECEIVE-ONLY | ✅ | 一致 |
| S5 | `eigrp stub connected summary leak-map LEAK` | ✅ | ✅ | — | — | ✅ | CONNECTED SUMMARY LEAKMAP | ✅ | 一致 |
| S6 | `eigrp stub-site 100:1` | ✅ | ✅ | ✅ | ✅ | — | CONNECTED STATIC SUMMARY REDISTRIBUTED | ✅ | 一致 |
