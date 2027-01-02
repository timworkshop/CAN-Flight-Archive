# CAN 航班智能分析助手

本目录是独立的只读 AI 分析服务，与现有机场看板、FR24 采集、历史回滚和 R2 备份工作流隔离。

## 数据来源
- 最新快照：`main/web-data/latest.json`，用于当前航班查询。
- 历史索引：`rolling-24h-arrival-archive/rolling-archive/history-arrivals.json`。
- 历史明细：历史索引指向的 `arrivals/YYYY/MM/YYYY-MM-DD.json` 每日文件。Worker 按需读取，不会每次下载所有历史文件。

## 功能
- 最新快照概况、航班筛选和分组统计。
- 历史归档日期、覆盖状态和记录数查询。
- 指定日期范围的历史航班检索。
- 历史航班按航空公司、出发地、机型分组。
- 最多七个已归档日期的记录量及主要航空公司/出发地比较。
- 航空公司中文名、英文名、IATA/ICAO 代码统一映射。

## 数据边界
- 只回答历史索引中实际存在的日期；未归档日期不推断。
- `coverage=partial` 是部分覆盖，不能视为完整全天；只有 `full` 才标记为完整覆盖。
- 历史归档不包含可靠的客货分类，不能据此判断客运/货运。
- 最新快照来自 FR24 到达航班时刻表，不等同于机场全部实际起降记录。
- `classification=unknown` 不推断为客运或货运。
- 所有时间按 Asia/Shanghai（北京时间）解释。

## Cloudflare 部署
Worker：`can-flight-ai-assistant`  
Bindings：Workers AI（`AI`）；Secret（`APP_TOKEN`）。  
模型：`@cf/zai-org/glm-4.7-flash`。

只读访问，不写入或修改任何采集数据、历史归档或 R2 备份。
