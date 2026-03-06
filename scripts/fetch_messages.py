#!/usr/bin/env python3
"""Fetch Feishu/Lark chat history messages via Open API.

Usage:
    python fetch_messages.py --chat-id oc_xxx --start 2026-03-02 --end 2026-03-06
    python fetch_messages.py --list-chats
    python fetch_messages.py --chat-name "极限突破" --days 7
    python fetch_messages.py --chat-name "补货群" --range 2026-03-01 2026-03-05

Environment variables:
    FEISHU_APP_ID      - Feishu app ID
    FEISHU_APP_SECRET  - Feishu app secret
"""

import argparse
import datetime
import json
import os
import sys
import time
import urllib.request
import urllib.error

BASE_URL = "https://open.feishu.cn/open-apis"
WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def api_request(method, path, token, data=None, params=None):
    """Make an API request to Feishu."""
    url = f"{BASE_URL}{path}"
    if params:
        query = "&".join(f"{k}={v}" for k, v in params.items() if v is not None)
        url = f"{url}?{query}"

    if method == "POST":
        body = json.dumps(data or {}).encode()
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
    else:
        req = urllib.request.Request(url, method="GET")

    if token:
        req.add_header("Authorization", f"Bearer {token}")

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 2 ** attempt
                print(f"Rate limited, waiting {wait}s...", file=sys.stderr)
                time.sleep(wait)
                continue
            raise
    return None


def get_token():
    """Get tenant access token."""
    app_id = os.environ.get("FEISHU_APP_ID")
    app_secret = os.environ.get("FEISHU_APP_SECRET")
    if not app_id or not app_secret:
        print("Error: FEISHU_APP_ID and FEISHU_APP_SECRET must be set", file=sys.stderr)
        sys.exit(1)

    resp = api_request("POST", "/auth/v3/tenant_access_token/internal", None,
                       {"app_id": app_id, "app_secret": app_secret})
    if resp and resp.get("code") == 0:
        return resp["tenant_access_token"]
    print(f"Error getting token: {resp}", file=sys.stderr)
    sys.exit(1)


def list_chats(token):
    """List all chats the bot is in."""
    chats = []
    page_token = None
    while True:
        params = {"page_size": "50"}
        if page_token:
            params["page_token"] = page_token
        resp = api_request("GET", "/im/v1/chats", token, params=params)
        if resp and resp.get("code") == 0:
            items = resp.get("data", {}).get("items", [])
            chats.extend(items)
            if not resp["data"].get("has_more"):
                break
            page_token = resp["data"].get("page_token")
        else:
            print(f"Error listing chats: {resp}", file=sys.stderr)
            break
    return chats


def find_chat_by_name(token, name):
    """Find a chat by name (fuzzy match)."""
    chats = list_chats(token)
    for chat in chats:
        if name in chat.get("name", ""):
            return chat
    return None


def get_members(token, chat_id):
    """Get chat members and build open_id -> name mapping."""
    members = {}
    page_token = None
    while True:
        params = {"member_id_type": "open_id", "page_size": "100"}
        if page_token:
            params["page_token"] = page_token
        resp = api_request("GET", f"/im/v1/chats/{chat_id}/members", token, params=params)
        if resp and resp.get("code") == 0:
            for m in resp.get("data", {}).get("items", []):
                members[m.get("member_id", "")] = m.get("name", "Unknown")
            if not resp["data"].get("has_more"):
                break
            page_token = resp["data"].get("page_token")
        else:
            print(f"Error getting members: {resp}", file=sys.stderr)
            break
    return members


def fetch_messages(token, chat_id, start_ts, end_ts=None):
    """Fetch all messages in a chat within the time range."""
    messages = []
    page_token = None
    while True:
        params = {
            "container_id_type": "chat",
            "container_id": chat_id,
            "start_time": str(start_ts),
            "page_size": "50",
            "sort_type": "ByCreateTimeAsc",
        }
        if end_ts:
            params["end_time"] = str(end_ts)
        if page_token:
            params["page_token"] = page_token

        resp = api_request("GET", "/im/v1/messages", token, params=params)
        if resp and resp.get("code") == 0:
            items = resp.get("data", {}).get("items", [])
            messages.extend(items)
            if not resp["data"].get("has_more"):
                break
            page_token = resp["data"].get("page_token")
        else:
            print(f"Error fetching messages: {resp}", file=sys.stderr)
            break
    return messages


def parse_message_content(msg):
    """Parse message content based on msg_type."""
    msg_type = msg.get("msg_type", "")
    body = msg.get("body", {})
    content_str = body.get("content", "")
    mentions = {m["key"]: m["name"] for m in msg.get("mentions", [])}

    if msg_type == "text":
        try:
            content = json.loads(content_str)
            text = content.get("text", "")
            for key, name in mentions.items():
                text = text.replace(key, f"@{name}")
            return text
        except (json.JSONDecodeError, TypeError):
            return content_str

    elif msg_type == "post":
        try:
            content = json.loads(content_str)
            # post content can be in zh_cn, en_us, etc.
            for lang in ["zh_cn", "en_us", "ja_jp"]:
                if lang in content:
                    title = content[lang].get("title", "")
                    paragraphs = content[lang].get("content", [])
                    texts = []
                    if title:
                        texts.append(f"**{title}**")
                    for para in paragraphs:
                        line_parts = []
                        for elem in para:
                            tag = elem.get("tag", "")
                            if tag == "text":
                                line_parts.append(elem.get("text", ""))
                            elif tag == "a":
                                line_parts.append(f"[{elem.get('text', '')}]({elem.get('href', '')})")
                            elif tag == "at":
                                line_parts.append(f"@{elem.get('user_name', elem.get('user_id', ''))}")
                            elif tag == "img":
                                line_parts.append("[图片]")
                            elif tag == "media":
                                line_parts.append("[视频]")
                        texts.append("".join(line_parts))
                    result = "\n".join(texts)
                    for key, name in mentions.items():
                        result = result.replace(key, f"@{name}")
                    return result if result else "[富文本消息]"
            return "[富文本消息]"
        except (json.JSONDecodeError, TypeError):
            return "[富文本消息]"

    elif msg_type == "image":
        return "[图片]"
    elif msg_type == "file":
        try:
            content = json.loads(content_str)
            return f"[文件: {content.get('file_name', '未知')}]"
        except (json.JSONDecodeError, TypeError):
            return "[文件]"
    elif msg_type == "media":
        return "[视频]"
    elif msg_type == "audio":
        return "[语音]"
    elif msg_type == "sticker":
        return "[表情]"
    elif msg_type == "interactive":
        try:
            content = json.loads(content_str)
            # Try to extract text from card
            header = content.get("header", {})
            title = header.get("title", {}).get("content", "")
            elements = content.get("elements", [])
            texts = []
            if title:
                texts.append(f"**{title}**")
            for elem in elements:
                if isinstance(elem, list):
                    # Nested array of elements
                    for sub in elem:
                        if isinstance(sub, dict):
                            if sub.get("tag") == "markdown":
                                texts.append(sub.get("content", ""))
                            elif sub.get("tag") == "div":
                                text_obj = sub.get("text", {})
                                if isinstance(text_obj, dict) and text_obj.get("content"):
                                    texts.append(text_obj["content"])
                elif isinstance(elem, dict):
                    if elem.get("tag") == "markdown":
                        texts.append(elem.get("content", ""))
                    elif elem.get("tag") == "div":
                        text_obj = elem.get("text", {})
                        if isinstance(text_obj, dict) and text_obj.get("content"):
                            texts.append(text_obj["content"])
            return "\n".join(texts) if texts else "[卡片消息]"
        except (json.JSONDecodeError, TypeError):
            return "[卡片消息]"
    elif msg_type == "system":
        try:
            content = json.loads(content_str)
            template = content.get("template", "")
            # Replace placeholders
            for key in ["from_user", "to_chatters"]:
                vals = content.get(key, [])
                if vals:
                    template = template.replace("{" + key + "}", "、".join(vals))
            return f"[系统] {template}"
        except (json.JSONDecodeError, TypeError):
            return "[系统消息]"
    elif msg_type == "merge_forward":
        return "[合并转发]"
    else:
        return f"[{msg_type}]"


def format_messages(messages, members, chat_name, start_date, end_date):
    """Format messages into Markdown."""
    lines = []
    lines.append(f"# 飞书群「{chat_name}」消息汇总\n")
    lines.append(f"> 生成时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"> 消息总数：{len(messages)} 条")
    lines.append(f"> 时间范围：{start_date} 至 {end_date}\n")

    current_date = None
    for msg in messages:
        ts_ms = int(msg.get("create_time", "0"))
        dt = datetime.datetime.fromtimestamp(ts_ms / 1000)
        date_str = dt.strftime("%Y-%m-%d")
        time_str = dt.strftime("%H:%M")
        weekday = WEEKDAYS[dt.weekday()]

        if date_str != current_date:
            current_date = date_str
            lines.append(f"\n## {date_str} {weekday}\n")

        # Sender name
        sender = msg.get("sender", {})
        sender_id = sender.get("id", "")
        sender_type = sender.get("sender_type", "")
        if sender_type == "app":
            name = members.get(sender_id, "机器人")
            if name == "Unknown":
                name = "机器人"
            name = f"{name}(机器人)"
        elif sender_id in members:
            name = members[sender_id]
        else:
            name = "系统" if not sender_id else sender_id[:8]

        content = parse_message_content(msg)
        is_reply = bool(msg.get("parent_id"))
        reply_tag = " (回复)" if is_reply else ""

        # Handle multi-line content
        content_lines = content.split("\n")
        first_line = content_lines[0]
        lines.append(f"**{time_str} {name}**{reply_tag}: {first_line}")
        for extra_line in content_lines[1:]:
            lines.append(f"  {extra_line}")
        lines.append("")

    return "\n".join(lines)


def parse_time_args(args):
    """Parse time arguments and return (start_timestamp, end_timestamp, description)."""
    now = datetime.datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if args.days:
        start = today - datetime.timedelta(days=args.days)
        return int(start.timestamp()), int(now.timestamp()), f"最近{args.days}天"

    if args.range:
        start = datetime.datetime.strptime(args.range[0], "%Y-%m-%d")
        end = datetime.datetime.strptime(args.range[1], "%Y-%m-%d").replace(
            hour=23, minute=59, second=59)
        return int(start.timestamp()), int(end.timestamp()), f"{args.range[0]}_{args.range[1]}"

    if args.period:
        period = args.period
        if period == "today":
            return int(today.timestamp()), int(now.timestamp()), "今天"
        elif period == "week":
            monday = today - datetime.timedelta(days=today.weekday())
            return int(monday.timestamp()), int(now.timestamp()), "本周"
        elif period == "month":
            first_day = today.replace(day=1)
            return int(first_day.timestamp()), int(now.timestamp()), "本月"

    # Default: this week
    monday = today - datetime.timedelta(days=today.weekday())
    return int(monday.timestamp()), int(now.timestamp()), "本周"


def main():
    parser = argparse.ArgumentParser(description="Fetch Feishu chat history")
    parser.add_argument("--list-chats", action="store_true", help="List all chats")
    parser.add_argument("--chat-id", help="Chat ID")
    parser.add_argument("--chat-name", help="Chat name (fuzzy match)")
    parser.add_argument("--days", type=int, help="Fetch messages from last N days")
    parser.add_argument("--period", choices=["today", "week", "month"], help="Time period")
    parser.add_argument("--range", nargs=2, metavar=("START", "END"), help="Date range YYYY-MM-DD")
    parser.add_argument("--output", "-o", help="Output file path")
    parser.add_argument("--no-summary", action="store_true", help="Skip discussion summary")
    args = parser.parse_args()

    token = get_token()

    if args.list_chats:
        chats = list_chats(token)
        print(f"Found {len(chats)} chats:\n")
        for c in chats:
            print(f"  {c['name']:30s}  chat_id: {c['chat_id']}")
        return

    # Find chat
    chat_id = args.chat_id
    chat_name = args.chat_name or ""
    if not chat_id:
        if not chat_name:
            print("Error: --chat-id or --chat-name is required", file=sys.stderr)
            sys.exit(1)
        chat = find_chat_by_name(token, chat_name)
        if not chat:
            print(f"Error: chat '{chat_name}' not found", file=sys.stderr)
            sys.exit(1)
        chat_id = chat["chat_id"]
        chat_name = chat["name"]

    # Parse time
    start_ts, end_ts, time_desc = parse_time_args(args)
    start_date = datetime.datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d")
    end_date = datetime.datetime.fromtimestamp(end_ts).strftime("%Y-%m-%d")

    print(f"Fetching messages from '{chat_name}' ({time_desc})...", file=sys.stderr)

    # Get members
    members = get_members(token, chat_id)
    print(f"Found {len(members)} members", file=sys.stderr)

    # Fetch messages
    messages = fetch_messages(token, chat_id, start_ts, end_ts)
    print(f"Fetched {len(messages)} messages", file=sys.stderr)

    if not messages:
        print("No messages found in the specified time range.")
        return

    # Format
    output = format_messages(messages, members, chat_name, start_date, end_date)

    # Save
    output_file = args.output or f"/tmp/feishu_chat_{chat_name}_{time_desc}.md"
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(output)

    print(f"\nSaved to: {output_file}")
    print(f"Messages: {len(messages)}")
    print(f"Period: {start_date} ~ {end_date}")
    print(f"Members: {len(members)}")

    # Print summary stats to stdout
    print(f"\n--- Output file: {output_file} ---")


if __name__ == "__main__":
    main()
