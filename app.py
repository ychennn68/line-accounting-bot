import os
import re
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
    PushMessageRequest
)
from linebot.v3.webhooks import (
    MessageEvent,
    TextMessageContent,
    FollowEvent
)
from dotenv import load_dotenv
from state_manager import state_manager

load_dotenv()

app = Flask(__name__)

channel_secret = os.getenv('LINE_CHANNEL_SECRET', 'YOUR_CHANNEL_SECRET')
channel_access_token = os.getenv('LINE_CHANNEL_ACCESS_TOKEN', 'YOUR_ACCESS_TOKEN')

configuration = Configuration(access_token=channel_access_token)
handler = WebhookHandler(channel_secret)

@app.route("/webhook", methods=['POST'])
def callback():
    # get X-Line-Signature header value
    signature = request.headers['X-Line-Signature']

    # get request body as text
    body = request.get_data(as_text=True)
    app.logger.info("Request body: " + body)

    # handle webhook body
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        app.logger.info("Invalid signature. Please check your channel access token/channel secret.")
        abort(400)

    return 'OK'

@handler.add(FollowEvent)
def handle_follow(event):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        intro_text = (
            "你好！我是一個記帳機器人 🤖\n"
            "你可以直接傳送記帳資訊給我，例如：\n"
            "「支出 晚餐 150」或「收入 薪水 50000」\n"
            "如果有漏掉的資訊，我會再問你喔！"
        )
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=intro_text)]
            )
        )

def parse_input(text, current_session):
    text = text.strip()
    
    # Try to determine if the user is just answering a missing field
    # If they only typed a number, it might be the amount
    if text.isdigit() and not current_session.get("amount"):
        current_session["amount"] = int(text)
        return current_session
        
    # If they typed income/expense
    if text in ["收入", "收"] and not current_session.get("type"):
        current_session["type"] = "收入"
        return current_session
    if text in ["支出", "支", "花費"] and not current_session.get("type"):
        current_session["type"] = "支出"
        return current_session

    # Otherwise, try to parse the full sentence or space-separated string
    parts = text.split()
    
    for part in parts:
        if part in ["收入", "收"]:
            current_session["type"] = "收入"
        elif part in ["支出", "支", "花費"]:
            current_session["type"] = "支出"
        elif part.isdigit():
            current_session["amount"] = int(part)
        else:
            # If we already have an item, append to it, otherwise set it
            if current_session.get("item"):
                current_session["item"] += f" {part}"
            else:
                current_session["item"] = part

    # Fallback: if no spaces, use regex to extract numbers
    if len(parts) == 1:
        amounts = re.findall(r'\d+', text)
        if amounts and not current_session.get("amount"):
            amount_val = amounts[-1]
            current_session["amount"] = int(amount_val)
            # Remove the number from text
            text = text.replace(amount_val, "").strip()
            
            if "收入" in text or "收" in text:
                current_session["type"] = "收入"
                text = text.replace("收入", "").replace("收", "").strip()
            elif "支出" in text or "支" in text:
                current_session["type"] = "支出"
                text = text.replace("支出", "").replace("支", "").strip()
                
            if text and not current_session.get("item"):
                current_session["item"] = text
                
    return current_session

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_id = event.source.user_id
    text = event.message.text
    
    if text == "取消":
        state_manager.clear_session(user_id)
        reply_text = "已取消目前的記帳操作。"
    else:
        current_session = state_manager.get_session(user_id) or {}
        updated_session = parse_input(text, current_session)
        
        missing = []
        if not updated_session.get("type"):
            missing.append("「收入/支出」")
        if not updated_session.get("item"):
            missing.append("「品項名稱」")
        if not updated_session.get("amount"):
            missing.append("「金額」")
            
        if missing:
            state_manager.set_session(user_id, updated_session)
            reply_text = f"還缺少 {', '.join(missing)} 喔！請補充（或輸入「取消」中止）："
        else:
            # We have all 3!
            t_type = updated_session["type"]
            t_amount = updated_session["amount"]
            t_item = updated_session["item"]
            
            new_balance = state_manager.add_transaction(user_id, t_type, t_amount)
            state_manager.clear_session(user_id)
            
            reply_text = f"✅ 已記錄：{t_type} - {t_item} (${t_amount})\n💰 目前餘額：${new_balance}"

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply_text)]
            )
        )

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
