import os
import re
import sqlite3
import threading
from flask import Flask, request, send_file, jsonify
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ==========================================
# 1. ዋና ቅንብሮች (Configuration)
# ==========================================
BOT_TOKEN = "9107898417:AAFtAghaKfAF52GAaqWgnJRB42zdTan1XeI"
RENDER_URL = "https://good-bingo-bot.onrender.com"
ADMIN_ID = 758213699
TELEBIRR_NUMBER = "0961068641"
TELEBIRR_NAME = "Natneal Ashebir"

# ==========================================
# 2. የዳታቤዝ (Database) ዝግጅት
# ==========================================
def init_db():
    conn = sqlite3.connect("bingo.db")
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        name TEXT,
        phone TEXT,
        balance REAL DEFAULT 0.0
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS deposits (
        tx_id TEXT PRIMARY KEY,
        amount REAL,
        used INTEGER DEFAULT 0
    )""")
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect("bingo.db")
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    user = c.fetchone()
    conn.close()
    return user

def save_user(user_id, name, phone=None):
    conn = sqlite3.connect("bingo.db")
    c = conn.cursor()
    user = get_user(user_id)
    if not user:
        c.execute("INSERT INTO users (user_id, name, phone, balance) VALUES (?, ?, ?, 0.0)", (user_id, name, phone))
    elif phone:
        c.execute("UPDATE users SET phone=? WHERE user_id=?", (phone, user_id))
    conn.commit()
    conn.close()

def update_balance(user_id, amount):
    conn = sqlite3.connect("bingo.db")
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
    conn.commit()
    conn.close()

# ==========================================
# 3. ጌም ስክሪን እና API (Flask Server)
# ==========================================
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "Good Bingo Bot is Running!"

@flask_app.route("/game")
def serve_game():
    file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game.html")
    return send_file(file_path)

@flask_app.route("/api/balance")
def api_balance():
    uid = int(request.args.get("uid", 0))
    user = get_user(uid)
    return jsonify({"balance": user[3] if user else 0.0})

@flask_app.route("/api/bet", methods=["POST"])
def api_bet():
    data = request.json
    uid = int(data.get("uid", 0))
    amt = float(data.get("amount", 0))
    user = get_user(uid)
    if not user or user[3] < amt:
        return jsonify({"ok": False, "balance": user[3] if user else 0.0})
    update_balance(uid, -amt)
    updated = get_user(uid)
    return jsonify({"ok": True, "balance": updated[3]})

@flask_app.route("/api/win", methods=["POST"])
def api_win():
    data = request.json
    uid = int(data.get("uid", 0))
    amt = float(data.get("amount", 0))
    update_balance(uid, amt)
    updated = get_user(uid)
    return jsonify({"ok": True, "balance": updated[3]})

@flask_app.route("/telebirr-webhook", methods=["POST"])
def telebirr_webhook():
    data = request.json or request.form.to_dict()
    msg = str(data.get("message", "")) + " " + str(data.get("text", ""))
    tx_match = re.search(r"([A-Z0-9]{10})", msg)
    amt_match = re.search(r"ETB\s*([\d,]+\.?\d*)", msg)
    if tx_match and amt_match:
        tx_id = tx_match.group(1)
        amount = float(amt_match.group(1).replace(",", ""))
        conn = sqlite3.connect("bingo.db")
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO deposits (tx_id, amount, used) VALUES (?, ?, 0)", (tx_id, amount))
        conn.commit()
        conn.close()
    return {"status": "ok"}

# ==========================================
# 4. የቴሌግራም ቦት ሜኑ እና ትዕዛዞች
# ==========================================
def main_menu():
    keyboard = [
        [KeyboardButton("🎱 Start Playing Bingo")],
        [KeyboardButton("📝 Register for an Account"), KeyboardButton("💰 Deposit Your Account")],
        [KeyboardButton("💵 Check Account Balance"), KeyboardButton("💸 Withdraw Funds")],
        [KeyboardButton("📖 View Game Instructions"), KeyboardButton("✉️ Invite Friends")],
        [KeyboardButton("☎️ Contact Support"), KeyboardButton("🚀 Start the Bot")]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    save_user(user.id, user.first_name)
    welcome = (
        f"🎉 እንኳን ወደ Good Bingo (ቢንጎ ዋን) በደህና መጡ {user.first_name}!\n\n"
        "👇 ከታች ያሉትን ቁልፎች በመጠቀም መጫወት ይጀምሩ፦"
    )
    await update.message.reply_text(welcome, reply_markup=main_menu())

async def admin_add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(context.args[0])
        amt = float(context.args[1])
        update_balance(uid, amt)
        await update.message.reply_text(f"✅ ለተጫዋች {uid} የ {amt} ብር ተጨምሯል።")
    except Exception:
        await update.message.reply_text("አጠቃቀም: /add USER_ID AMOUNT")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()
    user_data = get_user(user_id)
    if not user_data:
        save_user(user_id, update.effective_user.first_name)
        user_data = get_user(user_id)
    if any(k in text for k in ["Start", "Register", "Deposit", "Check", "Withdraw", "View", "Invite", "Contact"]):
        context.user_data["state"] = None

    state = context.user_data.get("state")

    if state == "WAITING_PHONE":
        save_user(user_id, update.effective_user.first_name, text)
        context.user_data["state"] = None
        await update.message.reply_text(f"✅ ስልክ ቁጥርዎ ({text}) በተሳካ ሁኔታ ተመዝግቧል!", reply_markup=main_menu())
        return

    if state == "WAITING_TX":
        tx_id = text.upper()
        conn = sqlite3.connect("bingo.db")
        c = conn.cursor()
        c.execute("SELECT amount, used FROM deposits WHERE tx_id=?", (tx_id,))
        row = c.fetchone()
        if row and row[1] == 0:
            c.execute("UPDATE deposits SET used=1 WHERE tx_id=?", (tx_id,))
            conn.commit()
            conn.close()
            update_balance(user_id, row[0])
            context.user_data["state"] = None
            await update.message.reply_text(f"✅ {row[0]} ብር ወደ ሂሳብዎ ገብቷል!", reply_markup=main_menu())
        else:
            conn.close()
            context.user_data["state"] = None
            await update.message.reply_text("❌ የትራንዛክሽን ቁጥሩ አልተገኘም ወይም ቀድሞ ጥቅም ላይ ውሏል።", reply_markup=main_menu())
        return

    if state == "WAITING_WITHDRAW":
        try:
            amt = float(text)
            if amt < 50:
                await update.message.reply_text("⚠️ ዝቅተኛው ወጪ 50 ብር ነው።")
            elif amt > user_data[3]:
                await update.message.reply_text("❌ በቂ ቀሪ ሂሳብ የለዎትም።")
            else:
                update_balance(user_id, -amt)
                context.user_data["state"] = None
                await update.message.reply_text(f"✅ የ {amt} ብር ወጪ ጥያቄዎ ተልኳል!", reply_markup=main_menu())
                await context.bot.send_message(ADMIN_ID, f"💸 ወጪ ጥያቄ:\nተጫዋች: {user_id}\nመጠን: {amt} ብር\nስልክ: {user_data[2]}")
        except ValueError:
            await update.message.reply_text("❌ እባክዎ ትክክለኛ ቁጥር ያስገቡ።")
        return

    if "Start the Bot" in text:
        context.user_data["state"] = None
        await start(update, context)

    elif "Start Playing Bingo" in text:
        game_link = f"{RENDER_URL}/game?uid={user_id}"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎮 ካርቴላ ይምረጡና ይጫወቱ (Open Game)", web_app=WebAppInfo(url=game_link))]
        ])
        msg = (
            f"🎱 Good Bingo ቀጥታ ጨዋታ\n\n"
            f"💵 ያለዎት ቀሪ ሂሳብ: {user_data[3]} ብር\n"
            "👇 ከታች ያለውን ቁልፍ በመጫን ጨዋታውን ይክፈቱ!"
        )
        await update.message.reply_text(msg, reply_markup=kb)

    elif "Register for an Account" in text:
        context.user_data["state"] = "WAITING_PHONE"
        await update.message.reply_text("📱 እባክዎ የቴሌብር ስልክ ቁጥርዎን ይጻፉ (ለምሳሌ: 0911223344)፦")

    elif "Deposit Your Account" in text:
        context.user_data["state"] = "WAITING_TX"
        await update.message.reply_text(
            f"💰 ብር ለማስገባት በቴሌብር ወደ:\n"
            f"📱 ቁጥር: {TELEBIRR_NUMBER}\n"
            f"👤 ስም: {TELEBIRR_NAME}\n\n"
            "ካስገቡ በኋላ የደረሰኝ ቁጥሩን (Transaction ID) እዚህ ይጻፉ፦"
        )

    elif "Check Account Balance" in text:
        await update.message.reply_text(f"💵 ያለዎት ቀሪ ሂሳብ: {user_data[3]} ብር")

    elif "Withdraw Funds" in text:
        context.user_data["state"] = "WAITING_WITHDRAW"
        await update.message.reply_text(f"💸 ቀሪ ሂሳብ: {user_data[3]} ብር\nማውጣት የሚፈልጉትን የብር መጠን ይጻፉ፦")

    elif "View Game Instructions" in text:
        await update.message.reply_text("📖 መመሪያ:\n1. ሂሳብ ይሙሉ\n2. Start Playing Bingo ይንኩ\n3. ካርቴላ መርጠው BINGO ሲሞሉ ያሸንፋሉ!")

    elif "Invite Friends" in text:
        bot_username = (await context.bot.get_me()).username
        await update.message.reply_text(f"✉️ ጓደኞችዎን በዚህ ሊንክ ይጋብዙ:\nhttps://t.me{bot_username}?start={user_id}")

    elif "Contact Support" in text:
        await update.message.reply_text("☎️ ለእገዛ አድሚኑን ያናግሩ።")

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    flask_app.run(host="0.0.0.0", port=port, use_reloader=False)

if __name__ == "__main__":
    init_db()
    threading.Thread(target=run_flask, daemon=True).start()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("add", admin_add))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Good Bingo Bot Started...")
    app.run_polling()
