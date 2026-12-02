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
    return """<!DOCTYPE html>
<html lang="am">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>Good Bingo - ቢንጎ ዋን</title>
  <script src="https://telegram.org"></script>
  <style>
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body { margin: 0; padding: 14px; background: #0f172a; color: #f8fafc; display: flex; flex-direction: column; align-items: center; min-height: 100vh; }
    .header { width: 100%; max-width: 420px; background: #1e293b; padding: 12px 16px; border-radius: 14px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; border: 1px solid #334155; }
    .badge { background: #10b981; color: #022c22; font-weight: 800; padding: 6px 12px; border-radius: 999px; font-size: 14px; }
    .card { width: 100%; max-width: 420px; background: #1e293b; border-radius: 16px; padding: 16px; border: 1px solid #334155; margin-bottom: 14px; }
    h2 { margin: 0 0 10px; font-size: 18px; color: #38bdf8; text-align: center; }
    .stakes { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 14px; }
    .stake-btn { background: #334155; color: #fff; border: 2px solid transparent; padding: 10px 4px; border-radius: 10px; font-weight: 700; cursor: pointer; }
    .stake-btn.active { border-color: #f59e0b; background: #78350f; }
    .cartelas { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; max-height: 210px; overflow-y: auto; padding: 4px; }
    .cartela-btn { background: #0f172a; color: #e2e8f0; border: 1px solid #475569; padding: 10px 0; border-radius: 8px; font-weight: 700; cursor: pointer; }
    .cartela-btn.selected { background: #2563eb; border-color: #60a5fa; color: #fff; }
    .btn-primary { width: 100%; background: linear-gradient(135deg, #10b981, #059669); color: #fff; border: none; padding: 14px; border-radius: 12px; font-size: 16px; font-weight: 800; cursor: pointer; margin-top: 12px; }
    .btn-bingo { width: 100%; background: linear-gradient(135deg, #f59e0b, #d97706); color: #fff; border: none; padding: 16px; border-radius: 12px; font-size: 20px; font-weight: 900; cursor: pointer; margin-top: 14px; }
    .called-box { display: flex; align-items: center; justify-content: space-between; background: #0f172a; padding: 12px; border-radius: 12px; margin-bottom: 12px; }
    .ball { width: 56px; height: 56px; border-radius: 50%; background: radial-gradient(circle at 30% 30%, #facc15, #ca8a04); color: #0f172a; font-weight: 900; font-size: 20px; display: flex; align-items: center; justify-content: center; }
    .history { display: flex; gap: 6px; overflow-x: auto; max-width: 240px; }
    .mini-ball { min-width: 34px; height: 34px; border-radius: 50%; background: #334155; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 700; }
    .bingo-header { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; text-align: center; font-weight: 900; font-size: 18px; margin-bottom: 6px; color: #facc15; }
    .board { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }
    .cell { aspect-ratio: 1; background: #0f172a; border: 1px solid #475569; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 18px; font-weight: 800; cursor: pointer; }
    .cell.marked { background: #10b981; color: #022c22; border-color: #34d399; }
    .cell.free { background: #3b82f6; color: #fff; font-size: 13px; }
    .hidden { display: none; }
    #statusMsg { text-align: center; font-weight: 700; margin-top: 10px; color: #fbbf24; }
  </style>
</head>
<body>
  <div class="header">
    <div>
      <div style="font-weight:800; font-size:16px;">🎱 Good Bingo</div>
      <div id="playerName" style="font-size:12px; color:#94a3b8;">ተጫዋች</div>
    </div>
    <div class="badge">💵 <span id="balance">0.00</span> ብር</div>
  </div>
  <div id="lobbyScreen" class="card">
    <h2>1. የውርርድ መጠን ይምረጡ</h2>
    <div class="stakes">
      <button class="stake-btn active" onclick="selectStake(10, this)">10 ብር</button>
      <button class="stake-btn" onclick="selectStake(20, this)">20 ብር</button>
      <button class="stake-btn" onclick="selectStake(50, this)">50 ብር</button>
      <button class="stake-btn" onclick="selectStake(100, this)">100 ብር</button>
    </div>
    <h2>2. ካርቴላ ይምረጡ (1 - 50)</h2>
    <div id="cartelaGrid" class="cartelas"></div>
    <button class="btn-primary" onclick="startGame()">🎮 ጨዋታውን ጀምር</button>
    <div id="lobbyError" style="color:#f87171; text-align:center; margin-top:8px; font-size:14px;"></div>
  </div>
  <div id="gameScreen" class="card hidden">
    <div class="called-box">
      <div style="display:flex; align-items:center; gap:10px;">
        <div id="currentBall" class="ball">--</div>
        <div>
          <div style="font-size:12px; color:#94a3b8;">የወጣ ቁጥር</div>
          <div id="prizeInfo" style="font-weight:800; color:#34d399;">ሽልማት: 0 ብር</div>
        </div>
      </div>
      <div id="ballHistory" class="history"></div>
    </div>
    <div class="bingo-header"><div>B</div><div>I</div><div>N</div><div>G</div><div>O</div></div>
    <div id="bingoBoard" class="board"></div>
    <button class="btn-bingo" onclick="claimBingo()">🎉 BINGO!</button>
    <div id="statusMsg"></div>
  </div>
  <script>
    const tg = window.Telegram.WebApp;
    tg.expand();
    const params = new URLSearchParams(window.location.search);
    const userId = params.get("uid") || (tg.initDataUnsafe?.user?.id || "0");
    document.getElementById("playerName").innerText = tg.initDataUnsafe?.user?.first_name || "ተጫዋች";
    let currentBalance = 0, selectedStake = 10, selectedCartela = 1, boardNumbers = [], marked = Array(25).fill(false), calledNumbers = [], callTimer = null;

    async function fetchBalance() {
      try {
        const res = await fetch(`/api/balance?uid=${userId}`);
        const data = await res.json();
        currentBalance = data.balance || 0;
        document.getElementById("balance").innerText = currentBalance.toFixed(2);
      } catch (e) {}
    }
    fetchBalance();

    const grid = document.getElementById("cartelaGrid");
    for (let i = 1; i <= 50; i++) {
      const btn = document.createElement("button");
      btn.className = "cartela-btn" + (i === 1 ? " selected" : "");
      btn.innerText = "#" + i;
      btn.onclick = () => { document.querySelectorAll(".cartela-btn").forEach(b => b.classList.remove("selected")); btn.classList.add("selected"); selectedCartela = i; };
      grid.appendChild(btn);
    }
    function selectStake(amt, el) { selectedStake = amt; document.querySelectorAll(".stake-btn").forEach(b => b.classList.remove("active")); el.classList.add("active"); }
    function generateCard() {
      const ranges = [[1,15],[16,30],[31,45],[46,60],[61,75]];
      let cols = ranges.map(([min, max]) => { let p = []; for (let n = min; n <= max; n++) p.push(n); return p.sort(() => Math.random() - 0.5).slice(0, 5); });
      let flat = [];
      for (let r = 0; r < 5; r++) for (let c = 0; c < 5; c++) flat.push(r === 2 && c === 2 ? "FREE" : cols[c][r]);
      return flat;
    }
    function getLetter(n) { return (n <= 15 ? "B" : n <= 30 ? "I" : n <= 45 ? "N" : n <= 60 ? "G" : "O") + n; }
    async function startGame() {
      const errEl = document.getElementById("lobbyError"); errEl.innerText = "";
      if (currentBalance < selectedStake) { errEl.innerText = "❌ በቂ ቀሪ ሂሳብ የለዎትም! እባክዎ በቦቱ Deposit ያድርጉ።"; return; }
      const res = await fetch("/api/bet", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ uid: userId, amount: selectedStake }) });
      const data = await res.json();
      if (!data.ok) { errEl.innerText = "❌ ሂሳብ መቀነስ አልተቻለም።"; return; }
      currentBalance = data.balance; document.getElementById("balance").innerText = currentBalance.toFixed(2);
      document.getElementById("lobbyScreen").classList.add("hidden"); document.getElementById("gameScreen").classList.remove("hidden");
      document.getElementById("prizeInfo").innerText = `ሽልማት: ${selectedStake * 5} ብር`;
      boardNumbers = generateCard(); marked = Array(25).fill(false); marked[12] = true; calledNumbers = []; renderBoard();
      let allNums = Array.from({length: 75}, (_, i) => i + 1).sort(() => Math.random() - 0.5);
      callTimer = setInterval(() => {
        if (allNums.length === 0) { clearInterval(callTimer); document.getElementById("statusMsg").innerText = "ጨዋታው አልቋል!"; return; }
        const next = allNums.pop(); calledNumbers.push(next); document.getElementById("currentBall").innerText = getLetter(next);
        const mb = document.createElement("div"); mb.className = "mini-ball"; mb.innerText = next; document.getElementById("ballHistory").prepend(mb);
      }, 2500);
    }
    function renderBoard() {
      const board = document.getElementById("bingoBoard"); board.innerHTML = "";
      boardNumbers.forEach((val, idx) => {
        const div = document.createElement("div");
        div.className = "cell" + (idx === 12 ? " free marked" : (marked[idx] ? " marked" : ""));
        div.innerText = val;
        div.onclick = () => {
          if (idx === 12) return;
          if (!calledNumbers.includes(val)) { document.getElementById("statusMsg").innerText = `⚠️ ${val} ገና አልወጣም!`; return; }
          marked[idx] = !marked[idx]; document.getElementById("statusMsg").innerText = ""; renderBoard();
        };
        board.appendChild(div);
      });
    }
        function checkWin() {
      const lines = [[0,1,2,3,4],[5,6,7,8,9],[10,11,12,13,14],[15,16,17,18,19],[20,21,22,23,24],[0,5,10,15,20],[1,6,11,16,21],[2,7,12,17,22],[3,8,13,18,23],[4,9,14,19,24],[0,6,12,18,24],[4,8,12,16,20]];
      return lines.some(line => line.every(i => marked[i]));
    }
    async function claimBingo() {
      if (!checkWin()) { document.getElementById("statusMsg").innerText = "❌ ገና BINGO አልሞሉም!"; return; }
      clearInterval(callTimer);
      const prize = selectedStake * 5;
      const res = await fetch("/api/win", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ uid: userId, amount: prize }) });
      const data = await res.json();
      currentBalance = data.balance; document.getElementById("balance").innerText = currentBalance.toFixed(2);
      document.getElementById("statusMsg").style.color = "#34d399";
      document.getElementById("statusMsg").innerText = `🎉 እንኳን ደስ አለዎት! ${prize} ብር አሸንፈዋል!`;
      setTimeout(() => { document.getElementById("gameScreen").classList.add("hidden"); document.getElementById("lobbyScreen").classList.remove("hidden"); }, 3000);
    }
  </script>
</body>
</html>"""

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
