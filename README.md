# Feishu Chat History

获取并整理飞书群聊/单聊的历史消息，输出结构化 Markdown。

零依赖，纯 Python 3.6+，兼容 Claude Code Skills / OpenClaw Skills 格式。

## 快速开始

```bash
git clone https://github.com/seareaf/feishu-chat-history.git
cd feishu-chat-history

export FEISHU_APP_ID=cli_xxx
export FEISHU_APP_SECRET=xxx

python3 scripts/fetch_messages.py --list-chats
python3 scripts/fetch_messages.py --chat-name "补货群" --period week
```

## 使用方式

```bash
# 列出机器人所在的所有群
python3 scripts/fetch_messages.py --list-chats

# 按群名 + 时间段
python3 scripts/fetch_messages.py --chat-name "补货群" --period week
python3 scripts/fetch_messages.py --chat-name "补货群" --period today
python3 scripts/fetch_messages.py --chat-name "补货群" --period month
python3 scripts/fetch_messages.py --chat-name "极限突破" --days 7

# 指定日期范围
python3 scripts/fetch_messages.py --chat-name "补货群" --range 2026-03-01 2026-03-05

# 指定输出路径
python3 scripts/fetch_messages.py --chat-name "补货群" --period week -o ./output.md

# 用 chat_id 直接指定
python3 scripts/fetch_messages.py --chat-id oc_xxx --period week
```

## 输出示例

```markdown
# 飞书群「补货群」消息汇总

> 生成时间：2026-03-06 09:39
> 消息总数：176 条
> 时间范围：2026-03-02 至 2026-03-06

## 2026-03-02 周一

**13:31 葛爱**: 今天只有这个紫色需要补货@周继宗
**13:32 周继宗**: 这个紫色出货快吗@胡一星
**13:34 周继宗** (回复): @葛爱 s加160 m加180吧
```

## 功能

- 自动分页拉取（单次 API 最多 50 条，脚本自动翻页）
- 群成员姓名映射（open_id → 真实姓名）
- 多消息类型解析：文本、富文本、图片、文件、视频、语音、表情、卡片、系统消息
- @提及还原为真实姓名
- 回复消息标记
- 按日期分组输出
- 频率限制自动重试（HTTP 429）

## 作为 Claude Code / OpenClaw Skill 使用

将本仓库 clone 到 skills 目录即可：

```bash
# Claude Code
git clone https://github.com/seareaf/feishu-chat-history.git ~/.claude/skills/feishu-chat-history

# OpenClaw
git clone https://github.com/seareaf/feishu-chat-history.git ~/openclaw/skills/feishu-chat-history
```

在环境变量中配置 `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET`。

## 飞书应用权限要求

| 权限 | 说明 |
|------|------|
| `im:message:readonly` | 读取消息 |
| `im:chat:readonly` | 读取群信息 |
| `im:chat.member:readonly` | 读取群成员 |

机器人必须在目标群中。

## 限制

- 免费版飞书消息仅保留 **180 天**
- 单次 API 最多返回 **50 条**，大量消息需多次分页
- API 有频率限制，超频返回 429（脚本自动重试）
- 图片/文件/视频等附件仅输出类型标记，不下载原文件

## License

MIT
