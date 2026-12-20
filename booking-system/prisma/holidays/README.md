# 官方日曆表（放假日）

每年人事行政總處公布次年「政府行政機關辦公日曆表」後，新增 `YYYY.csv`（格式見既有檔頭）。

## ⚠️ 新增 2028.csv 時，官網要一起更新（2026-12-20 院長交代）

官網有兩處寫死了 2026-12～2027 年的放假日日期，2028 年日曆表進 repo 時要同批改成新一年的日期（含補假與星期幾），否則會過期：

1. `services/weekend-pediatrics.html` 隱藏區 `#ai-knowledge-block` 的段落〈台南元旦、228 和平紀念日、兒童節與清明節……有看診嗎（國定假日門診確認方式）〉
2. `llms-full.txt` 的 Q&A〈台南元旦、228 和平紀念日、兒童節、清明節……立欣診所有看診嗎？〉

改完照 `seo-geo-content` 模式 A 收尾（R4：`dateModified` 不跳；merge 後 IndexNow 送 `weekend-pediatrics`）。之後每年新增日曆表都照做。
