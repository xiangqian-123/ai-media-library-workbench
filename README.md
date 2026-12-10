# 选题工作台（本地采集版）

带小红书 AI 自媒体船员从零搭一个本地选题工作台：**爆款库 / 选题库 / 采集批次 / 设置**。

- **关键词采集走本地采集器，免费**——小红书用 MediaCrawler、抖音用本地 scraper，只存封面 + 数据 + 跳转链接，不下载正文。
- 单链接采集才用到付费服务（Get笔记提正文 + TikHub 补资料），按需启用。
- AI 生成一句话选题走本机已登录的 Claude Code / Codex / WorkBuddy，不另买模型 API。

## 怎么装

把下面这段话发给你的 AI（Claude Code / Codex / WorkBuddy，哪个已登录用哪个）：

> 帮我把这个仓库 clone 下来、搭成一个能用的选题工作台：https://github.com/xiangqian-123/ai-media-library-workbench 。先读《搭建手册.md》，然后一步步装：装 Python、uv、Playwright，clone MediaCrawler，init 工作台，启动，验证关键词采集（小红书扫码、抖音扫码）。搭完告诉我怎么打开。

剩下的 clone、装依赖、排错全是 AI 的活，装完它会给你一个本机地址，浏览器打开就是工作台。

## 目录

| 路径 | 是什么 |
|---|---|
| `skill/ai-media-library/` | 工作台程序（Skill，本地采集扩展已内建） |
| `douyin/scraper.py` | 抖音采集器 |
| `搭建手册.md` | 从零搭建的完整步骤（给 AI 或人看） |

`MediaCrawler/` 不在仓库里（第三方开源项目），由 AI clone 官方仓库。

## 说明

- 关键词采集免费；小红书单次最多 2 个关键词、抖音最多 3 个，避免触发风控。
- 采集器路径在 `skill/ai-media-library/scripts/providers.py` 里按仓库布局自动探测，布局不同时用环境变量覆盖（见《搭建手册.md》）。
