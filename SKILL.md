---
name: feishu-chat-history
description: 获取并整理飞书群聊或单聊的历史消息。支持按时间范围筛选，自动分页拉取，解析多种消息类型，输出结构化 Markdown。用法：/feishu-chat-history 极限突破 本周 或 /feishu-chat-history 张三 最近3天
metadata: {"openclaw":{"requires":{"env":["FEISHU_APP_ID","FEISHU_APP_SECRET"]},"emoji":"💬"}}
---

# 飞书聊天记录整理

获取飞书群聊或单聊的历史消息，整理为结构化 Markdown 并生成讨论总结。

## 触发方式

- `/feishu-chat-history 极限突破 本周` — 获取"极限突破"群本周消息
- `/feishu-chat-history 补货群 最近3天` — 获取"补货群"最近3天消息
- `/feishu-chat-history 补货群 2026-03-01 2026-03-05` — 指定日期范围
- `/feishu-chat-history 张三 本周` — 获取与"张三"的单聊本周消息
- `/feishu-chat-history list` — 列出机器人所在的所有群

## 环境变量

需要在环境变量中配置：
- `FEISHU_APP_ID` — 飞书应用的 App ID
- `FEISHU_APP_SECRET` — 飞书应用的 App Secret

## 执行流程

### Step 1: 获取 Token

```bash
curl -s -X POST 'https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal' \
  -H 'Content-Type: application/json' \
  -d "{\"app_id\":\"$FEISHU_APP_ID\",\"app_secret\":\"$FEISHU_APP_SECRET\"}"
```

从返回 JSON 中提取 `tenant_access_token`，后续所有请求都在 Header 中带上：
```
Authorization: Bearer {tenant_access_token}
```

Token 有效期 2 小时。如果请求返回 token 过期错误，重新获取。

### Step 2: 查找目标会话

**列出所有群（群聊场景）：**
```
GET /open-apis/im/v1/chats?page_size=50
```

从返回的 `items` 中匹配用户指定的群名（模糊匹配 `name` 字段），获取 `chat_id`。

如果用户输入 `list`，直接列出所有群名和 chat_id 后结束。

**单聊场景：**
需要先通过通讯录 API 查找用户：
```
POST /open-apis/contact/v3/users/batch_get_id
Body: {"emails":[],"mobiles":["手机号"]}
```
或根据已知的 open_id 直接构造。单聊的 container_id 可通过消息 API 的 `chat_id` 获取。

### Step 3: 解析时间范围

将用户输入的时间描述转换为 Unix 时间戳（秒）：

| 用户输入 | start_time | end_time |
|---------|-----------|---------|
| 本周 | 本周一 00:00:00 | 当前时间 |
| 今天 | 今天 00:00:00 | 当前时间 |
| 最近N天 | N天前 00:00:00 | 当前时间 |
| 本月 | 本月1号 00:00:00 | 当前时间 |
| YYYY-MM-DD YYYY-MM-DD | 起始日 00:00:00 | 结束日 23:59:59 |

用 Python 计算时间戳：
```python
python3 -c "import datetime; start=datetime.datetime(Y,M,D); print(int(start.timestamp()))"
```

### Step 4: 获取群成员列表（姓名映射）

```
GET /open-apis/im/v1/chats/{chat_id}/members?member_id_type=open_id&page_size=100
```

构建 `open_id → name` 的映射字典，用于后续将消息中的发送者 ID 替换为真实姓名。

如果成员超过 100 人，用 `page_token` 翻页。

### Step 5: 分页拉取消息

```
GET /open-apis/im/v1/messages?container_id_type=chat&container_id={chat_id}&start_time={start}&end_time={end}&page_size=50&sort_type=ByCreateTimeAsc
```

**关键参数：**
- `page_size`：最大 50
- `sort_type`：`ByCreateTimeAsc`（按时间正序）
- `page_token`：翻页标识

**分页循环：**
```
while has_more:
    请求 API（带 page_token）
    收集 items 到消息列表
    更新 page_token
```

**注意事项：**
- 免费版飞书仅保留 180 天消息，超出范围的消息无法获取
- 频率限制：超频会返回 HTTP 429，遇到时等待 1-2 秒后重试
- 每页最多 50 条，大群可能需要多次请求

### Step 6: 解析消息内容

根据 `msg_type` 字段解析 `body.content`（JSON 字符串）：

| msg_type | 解析方式 |
|----------|---------|
| `text` | `JSON.parse(content).text`，替换 `@_user_N` 为真实姓名 |
| `post` | 遍历 `content.{lang}.content[][]`，拼接所有 `tag=text` 的文本 |
| `image` | 输出 `[图片]` |
| `file` | 输出 `[文件: 文件名]`（从 content 中提取 file_name） |
| `media` | 输出 `[视频]` |
| `audio` | 输出 `[语音]` |
| `sticker` | 输出 `[表情]` |
| `interactive` | 尝试提取卡片中的文本，复杂卡片输出 `[卡片消息]` |
| `system` | 提取 `template` 中的系统消息文本 |
| `merge_forward` | 输出 `[合并转发]` |

**@提及处理：**
消息的 `mentions` 数组包含被 @ 的用户信息。用 `mentions[].name` 替换消息文本中的 `@_user_N` 占位符。

**回复消息：**
如果消息有 `parent_id`（回复某条消息），在输出中标注 `(回复)`。

### Step 7: 格式化输出

按日期分组，生成 Markdown 文件：

```markdown
# 飞书群「{群名}」消息汇总

> 生成时间：YYYY-MM-DD HH:MM
> 消息总数：N 条
> 时间范围：YYYY-MM-DD 至 YYYY-MM-DD

## YYYY-MM-DD 周X

**HH:MM 姓名**: 消息内容
**HH:MM 姓名** (回复): @某人 回复内容
**HH:MM 姓名**: [图片]

## YYYY-MM-DD 周X
...
```

时间格式用 `HH:MM`（24小时制）。星期用中文（周一至周日）。

### Step 8: 生成讨论总结

在消息记录末尾追加总结章节：

```markdown
## 讨论总结

### 主要话题
（按话题分类列出讨论内容，每个话题 2-3 句话概括）

### 达成的结论与决策
（列出明确达成的结论，用 bullet points）

### 待办 / 未解决问题
（用 checkbox 格式列出）

### 关键数据
（如有重要数字、金额、日期等，用表格汇总）
```

### Step 9: 保存文件

保存到 `/tmp/feishu_chat_{群名}_{时间描述}.md`。

输出文件路径和关键统计（消息数、时间范围、参与人数），在对话中只展示总结摘要。

## 权限要求

飞书应用需要以下权限：
- `im:message:readonly` — 读取消息
- `im:chat:readonly` — 读取群信息
- `im:chat.member:readonly` — 读取群成员
- 机器人必须在目标群中

## 限制

- 免费版飞书消息仅保留 **180 天**
- 单次 API 最多返回 **50 条**消息，大量消息需要多次分页
- API 有频率限制，超频返回 429
- 图片/文件/视频等附件只输出类型标记，不下载原文件
