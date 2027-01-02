# CAN 航班智能分析助手（原型）

本目录是与现有 FR24 采集、历史回滚和 R2 备份完全隔离的 AI 分析原型。

## 目标
- 使用 Cloudflare Workers AI 的 @cf/zai-org/glm-4.7-flash。
- 读取公开的 web-data/latest.json，按需执行确定性统计和筛选。
- 用中文回答航班查询，并标明数据快照时间。
- 只读，不写入或修改任何航班数据。

## 当前功能
- 最新快照概况。
- 按航班号、航空公司、出发地、机型、注册号、状态筛选。
- 按航空公司、出发地、机型、分类、状态分组统计。
- 中文自然语言问答和浏览器标签页内的短期上下文。

## 当前限制
- 仅分析最新快照，不做跨日趋势比较。
- 不将 unknown 推断为客运或货运。
- 数据源为 FR24 到达时刻表快照，不等于机场全部实际起降记录。
- 使用 Bearer 密钥保护，并对单 IP 做进程内基础限流。

## Cloudflare 部署
Worker 名称：can-flight-ai-assistant
Bindings：Workers AI（AI）；Secret（APP_TOKEN）。
模型：@cf/zai-org/glm-4.7-flash。

此原型不修改现有 can 看板 Worker、FR24 采集工作流、历史回滚工作流或 R2 备份工作流。