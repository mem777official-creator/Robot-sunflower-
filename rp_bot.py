import os
import time
import random
import sqlite3
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import telebot
from telebot import types

TOKEN = "7959832073:AAFhXzF763FrrFQMA13Hfb-uCyAQdZimNas"
ADMIN_ID = 8392665953
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rp_game.db")
COUNTRY_NAME = "Республика Подсолнухов"
CAPITAL_NAME = "Солнцеград (столица)"

bot = telebot.TeleBot(TOKEN)
db_lock = threading.RLock()
pending = {}
waiting_input = {}

last_action_at = {}
spam_warns = {}
SPAM_CD = 0.7
SPAM_MAX_WARNS = 3
PENDING_TTL = 300

def check_spam(uid, chat_id=None):
    if uid == ADMIN_ID:
        return False
    now = time.time()
    with db_lock, db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS banned_users (user_id INTEGER PRIMARY KEY, banned_at REAL)")
        banned = c.execute("SELECT 1 FROM banned_users WHERE user_id = ?", (uid,)).fetchone()
    if banned:
        return True

    prev = last_action_at.get(uid, 0.0)
    if now - prev < SPAM_CD:
        count, last_warn = spam_warns.get(uid, (0, 0.0))
        if now - last_warn > 60:
            count = 0
        count += 1
        if count >= SPAM_MAX_WARNS:
            spam_warns.pop(uid, None)
            with db_lock, db() as c:
                c.execute(
                    "INSERT OR REPLACE INTO banned_users (user_id, banned_at) VALUES (?, ?)",
                    (uid, now),
                )
                c.commit()
            if chat_id:
                try:
                    bot.send_message(chat_id, "Вы забанены навсегда за спам.")
                except Exception:
                    pass
        else:
            spam_warns[uid] = (count, now)
            if chat_id and now - last_warn >= 1.5:
                try:
                    bot.send_message(
                        chat_id,
                        f"Не спамьте! Предупреждение {count}/{SPAM_MAX_WARNS}. "
                        f"На {SPAM_MAX_WARNS}-м будет бан навсегда.",
                    )
                except Exception:
                    pass
        return True

    last_action_at[uid] = now
    if len(last_action_at) > 5000:
        cutoff = now - 60
        for k in [k for k, v in last_action_at.items() if v < cutoff]:
            last_action_at.pop(k, None)
    if len(pending) > 200:
        for k in [k for k, v in pending.items() if now - v.get("ts", now) > PENDING_TTL]:
            pending.pop(k, None)
    return False

class AliveHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

def start_http():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), AliveHandler).serve_forever()

threading.Thread(target=start_http, daemon=True).start()

LOCATIONS = {
    "station": "Вокзал (Солнцеград)",
    "mfc": "МФЦ",
    "photo": "Фотостудия",
    "bank": "Банк",
    "mall": "Торговый центр",
    "job": "Офис работ",
    "casino": "Казино",
    "dorm": "Общага",
}

CLOTHES = {
    "peasant": ("Обноски сельского", 0, 0, 10, 10),
    "mid": ("Одежда среднего класса", 2500, 60, 50, 25),
    "suit": ("Официальный костюм", 8500, 110, 80, 60),
    "custom": ("Костюм на заказ", 35000, 220, 140, 140),
}

CARE = {
    "none": ("Нет", 0, 0),
    "gels": ("Гели для ухода за собой", 450, 12),
    "cheap": ("Дешёвые духи", 1200, 35),
    "elite": ("Элитные духи", 4500, 85),
    "imp": ("Импортные духи и уход", 12000, 220),
    "cosm": ("Личный косметолог", 40000, 550),
}

JOBS = {
    "flyers": ("Развешивать листовки", 650, 5, 10, 600),
    "courier": ("Подработка курьером", 1400, 15, 35, 2400),
    "sweeper": ("Подметать двор", 2600, -30, 45, 14400),
}

OFFICIAL_JOBS = {
    "inspector": ("Инспектор МФЦ", 2500, 2200, 25, 35, 28800),
    "analyst": ("Аналитик Банка", 6000, 4200, 45, 45, 43200),
    "minister": ("Министр Солнцеграда", 15000, 8000, 80, 60, 86400),
}

PERKS = {
    "coffee": ("Эспрессо Подсолнуха", 350, "hp", 80, "+80 HP сразу"),
    "tea": ("Чай с облепихой", 600, "honor", 60, "+60 чести сразу"),
    "case": ("Кейс удачи", 1500, "case", 0, "От 500 до 4500 солн. (налог 10%)"),
}

def db():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c

def record_rate(c, rate, ts=None):
    c.execute(
        "INSERT INTO rate_history (ts, rate) VALUES (?, ?)",
        (ts if ts is not None else time.time(), float(rate)),
    )
    c.execute(
        "DELETE FROM rate_history WHERE id NOT IN "
        "(SELECT id FROM rate_history ORDER BY id DESC LIMIT 30)"
    )

def init_db():
    now = time.time()
    with db_lock, db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS banned_users (user_id INTEGER PRIMARY KEY, banned_at REAL)")
        c.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "user_id INTEGER PRIMARY KEY, username TEXT, strength INTEGER DEFAULT 10, "
            "money INTEGER DEFAULT 5000, kotollars REAL DEFAULT 0, hp INTEGER DEFAULT 100, "
            "base_max_hp INTEGER DEFAULT 100, honor INTEGER DEFAULT 100, max_honor INTEGER DEFAULT 100, "
            "clothes TEXT DEFAULT 'peasant', care TEXT DEFAULT 'none', photos INTEGER DEFAULT 0, "
            "has_passport INTEGER DEFAULT 0, quest_stage INTEGER DEFAULT 0, location TEXT DEFAULT 'station', "
            "vip_perk INTEGER DEFAULT 0, streak INTEGER DEFAULT 0, cd_bonus REAL DEFAULT 0, "
            "cd_food REAL DEFAULT 0, cd_courier REAL DEFAULT 0, cd_flyers REAL DEFAULT 0, "
            "cd_sweeper REAL DEFAULT 0, cd_inspector REAL DEFAULT 0, cd_analyst REAL DEFAULT 0, "
            "cd_minister REAL DEFAULT 0, last_daily REAL DEFAULT 0, disqualified INTEGER DEFAULT 0)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS inventory ("
            "user_id INTEGER, item_key TEXT, qty INTEGER DEFAULT 0, "
            "PRIMARY KEY (user_id, item_key))"
        )
        c.execute("CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, v REAL)")
        c.execute(
            "CREATE TABLE IF NOT EXISTS rate_history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, rate REAL)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS loans ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, remaining REAL, "
            "created_at REAL, last_interest REAL, last_overdue REAL)"
        )
        for col, spec in [
            ("vip_perk", "INTEGER DEFAULT 0"),
            ("streak", "INTEGER DEFAULT 0"),
            ("cd_bonus", "REAL DEFAULT 0"),
            ("cd_inspector", "REAL DEFAULT 0"),
            ("cd_analyst", "REAL DEFAULT 0"),
            ("cd_minister", "REAL DEFAULT 0"),
        ]:
            try:
                c.execute(f"ALTER TABLE users ADD COLUMN {col} {spec}")
            except sqlite3.OperationalError:
                pass
        c.execute("UPDATE users SET vip_perk = 0 WHERE user_id != ?", (ADMIN_ID,))
        c.execute(
            "UPDATE users SET vip_perk = 1, has_passport = 1, quest_stage = 3, disqualified = 0 "
            "WHERE user_id = ?",
            (ADMIN_ID,),
        )
        c.execute("INSERT OR IGNORE INTO state (k, v) VALUES ('treasury', 0)")
        c.execute("INSERT OR IGNORE INTO state (k, v) VALUES ('kotollar_rate', 50)")
        c.execute("INSERT OR IGNORE INTO state (k, v) VALUES ('rate_updated_at', ?)", (now,))
        cnt_hist = c.execute("SELECT COUNT(*) AS cnt FROM rate_history").fetchone()["cnt"]
        if cnt_hist == 0:
            cur_rate = c.execute("SELECT v FROM state WHERE k = 'kotollar_rate'").fetchone()["v"]
            record_rate(c, cur_rate, now)
        c.commit()
def state_val(key):
    with db_lock, db() as c:
        row = c.execute("SELECT v FROM state WHERE k = ?", (key,)).fetchone()
        return row["v"] if row else 0.0

def add_item(c, uid, key, qty=1):
    c.execute(
        "INSERT INTO inventory (user_id, item_key, qty) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id, item_key) DO UPDATE SET qty = qty + ?",
        (uid, key, qty, qty),
    )

def max_hp(u):
    return u["base_max_hp"] + CLOTHES[u["clothes"]][2]

def daily_hp(u):
    return 50 + CLOTHES[u["clothes"]][3]

def daily_hon(u):
    bonus = 150 if u["user_id"] == ADMIN_ID else 0
    return CLOTHES[u["clothes"]][4] + CARE[u["care"]][2] + bonus

def fmt_sec(sec):
    sec = max(0, int(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    if h:
        return f"{h} ч {m} мин"
    if m:
        return f"{m} мин {s} сек"
    return f"{s} сек"

def safe_send(chat_id, msg_id, txt, kb=None):
    if msg_id:
        try:
            bot.edit_message_text(txt, chat_id, msg_id, reply_markup=kb)
            return
        except Exception as e:
            if "message is not modified" in str(e).lower():
                return
    try:
        bot.send_message(chat_id, txt, reply_markup=kb)
    except Exception as e:
        print("Ошибка отправки:", e)

def build_rate_chart():
    with db_lock, db() as c:
        rows = c.execute(
            "SELECT rate FROM rate_history ORDER BY id DESC LIMIT 12"
        ).fetchall()
    vals = [r["rate"] for r in reversed(rows)]
    if not vals:
        vals = [state_val("kotollar_rate")]
    lo, hi = min(vals), max(vals)
    span = max(0.01, hi - lo)
    blocks = "▁▂▃▄▅▆▇█"
    lines = []
    for i, v in enumerate(vals, 1):
        idx = int(round((v - lo) / span * (len(blocks) - 1))) if hi > lo else 4
        bar = blocks[idx] * (idx + 2)
        lines.append(f"{i:02d}. {bar} {v:.2f}")
    return "\n".join(lines)

def get_user(tg_user):
    now = time.time()
    uname = (tg_user.username or "").lower()
    adm = tg_user.id == ADMIN_ID
    with db_lock, db() as c:
        r = c.execute("SELECT v FROM state WHERE k = 'rate_updated_at'").fetchone()
        if r and now - r["v"] >= 86400:
            days = int((now - r["v"]) // 86400)
            rate = c.execute("SELECT v FROM state WHERE k = 'kotollar_rate'").fetchone()["v"]
            for step in range(1, days + 1):
                factor = random.choice([0.75, 0.9, 1.15, 1.35])
                rate = round(max(10.0, min(500.0, rate * factor)), 2)
                record_rate(c, rate, r["v"] + step * 86400)
            c.execute("UPDATE state SET v = ? WHERE k = 'kotollar_rate'", (rate,))
            c.execute("UPDATE state SET v = ? WHERE k = 'rate_updated_at'", (r["v"] + days * 86400,))

        row = c.execute("SELECT * FROM users WHERE user_id = ?", (tg_user.id,)).fetchone()
        if not row:
            c.execute(
                "INSERT INTO users (user_id, username, has_passport, quest_stage, vip_perk, last_daily) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (tg_user.id, uname, 1 if adm else 0, 3 if adm else 0, 1 if adm else 0, now),
            )
            if adm:
                add_item(c, tg_user.id, "case", 2)
                add_item(c, tg_user.id, "tea", 2)
        else:
            if uname and row["username"] != uname:
                c.execute("UPDATE users SET username = ? WHERE user_id = ?", (uname, tg_user.id))
            if adm and (row["has_passport"] == 0 or row["disqualified"] == 1 or row["vip_perk"] == 0):
                c.execute(
                    "UPDATE users SET has_passport = 1, quest_stage = 3, vip_perk = 1, disqualified = 0 "
                    "WHERE user_id = ?",
                    (tg_user.id,),
                )
            elif not adm and row["vip_perk"] != 0:
                c.execute("UPDATE users SET vip_perk = 0 WHERE user_id = ?", (tg_user.id,))
        c.commit()

        u = dict(c.execute("SELECT * FROM users WHERE user_id = ?", (tg_user.id,)).fetchone())
        if now - u["last_daily"] >= 86400 and not u["disqualified"]:
            days = int((now - u["last_daily"]) // 86400)
            nhp = min(max_hp(u), u["hp"] + daily_hp(u) * days)
            nhon = u["honor"] + daily_hon(u) * days
            c.execute(
                "UPDATE users SET hp = ?, honor = ?, max_honor = MAX(max_honor, ?), last_daily = ? "
                "WHERE user_id = ?",
                (nhp, nhon, nhon, u["last_daily"] + days * 86400, tg_user.id),
            )

        for ln in c.execute("SELECT * FROM loans WHERE user_id = ?", (tg_user.id,)).fetchall():
            if now - ln["last_interest"] >= 172800:
                per = int((now - ln["last_interest"]) // 172800)
                c.execute(
                    "UPDATE loans SET remaining = ?, last_interest = ? WHERE id = ?",
                    (ln["remaining"] * (1.02 ** per), ln["last_interest"] + per * 172800, ln["id"]),
                )
            if now - ln["created_at"] > 1728000 and now - ln["last_overdue"] >= 86400:
                od = int((now - ln["last_overdue"]) // 86400)
                for _ in range(od):
                    cur = c.execute("SELECT * FROM users WHERE user_id = ?", (tg_user.id,)).fetchone()
                    cln = c.execute("SELECT remaining FROM loans WHERE id = ?", (ln["id"],)).fetchone()
                    if not cln or cln["remaining"] <= 0:
                        break
                    pen = int(cur["max_honor"] * 0.2)
                    if cur["money"] > 0:
                        paid = min(max(1, cur["money"] // 2), cln["remaining"])
                        c.execute(
                            "UPDATE users SET money = money - ?, honor = MAX(0, honor - ?) WHERE user_id = ?",
                            (paid, pen, tg_user.id),
                        )
                        c.execute("UPDATE loans SET remaining = remaining - ? WHERE id = ?", (paid, ln["id"]))
                    else:
                        nb = cur["money"] - cln["remaining"]
                        disq = 1 if (nb <= -1000 and not adm) else 0
                        c.execute(
                            "UPDATE users SET honor = 0, has_passport = ?, money = ?, disqualified = ? "
                            "WHERE user_id = ?",
                            (1 if adm else 0, nb, disq, tg_user.id),
                        )
                        c.execute("DELETE FROM loans WHERE id = ?", (ln["id"],))
                        break
                c.execute(
                    "UPDATE loans SET last_overdue = ? WHERE id = ?",
                    (ln["last_overdue"] + od * 86400, ln["id"]),
                )

        c.commit()
        return dict(c.execute("SELECT * FROM users WHERE user_id = ?", (tg_user.id,)).fetchone())

def confirm(chat_id, msg_id, uid, title, act, payload, back):
    tok = f"{uid}-{int(time.time() * 1000)}-{random.randint(10, 99)}"
    pending[tok] = {"uid": uid, "act": act, "payload": payload, "back": back, "ts": time.time()}
    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("Подтвердить", callback_data="cfm:" + tok),
        types.InlineKeyboardButton("Отказаться", callback_data="cnc:" + tok),
    )
    safe_send(chat_id, msg_id, f'Вы уверены "{title}" совершить его?', kb)

def show_menu(chat_id, msg_id, tg_user, menu, note=""):
    u = get_user(tg_user)
    adm = u["user_id"] == ADMIN_ID
    if u["disqualified"]:
        safe_send(chat_id, msg_id, "Вы дисквалифицированы (баланс достиг -1000 солнышек). Начать заново нельзя.")
        return
    kb = types.InlineKeyboardMarkup()
    pref = (note + "\n\n") if note else ""
    if menu == "main":
        role = "Главный (Админ)" if adm else "Гражданин"
        q_map = {
            0: "Квест «Я гражданин Республики Подсолнухов»: сделайте 2 фото на паспорт в фотостудии.",
            1: "Квест «Я гражданин Республики Подсолнухов»: оформите паспорт в МФЦ.",
            3: "Обучение завершено.",
        }
        q = q_map.get(u["quest_stage"], "Обучение завершено.")
        vip_txt = " | Пропуск Главного: активен" if adm else ""
        txt = (
            f"{pref}Страна: {COUNTRY_NAME} | Город: {CAPITAL_NAME}\n"
            f"Статус: {role} | Локация: {LOCATIONS[u['location']]}\n"
            f"Солнышки: {u['money']} | Котоллары: {u['kotollars']:.2f}\n"
            f"Здоровье: {u['hp']}/{max_hp(u)} (+{daily_hp(u)}/день)\n"
            f"Честь: {u['honor']} (+{daily_hon(u)}/день){vip_txt}\n"
            f"Одежда: {CLOTHES[u['clothes']][0]} | Уход: {CARE[u['care']][0]}\n"
            f"Паспорт: {'Есть' if u['has_passport'] else 'Нет'} | Фото: {u['photos']}\n\n{q}"
        )
        lk = "" if u["has_passport"] else " (нужен паспорт)"
        kb.add(types.InlineKeyboardButton("Инвентарь", callback_data="nav:inv"))
        kb.add(types.InlineKeyboardButton("Ништяки и бонус дня", callback_data="nav:perks"))
        for code, label in [
            ("photo", "Фотостудия"),
            ("mfc", "МФЦ"),
            ("bank", "Банк" + lk),
            ("mall", "Торговый центр" + lk),
            ("job", "Офис работ" + lk),
            ("casino", "Казино" + lk),
            ("dorm", "Общага" + lk),
        ]:
            kb.add(types.InlineKeyboardButton(label, callback_data="go:" + code))
        if adm:
            kb.add(types.InlineKeyboardButton("Пульт Главного", callback_data="nav:admin"))
            kb.add(types.InlineKeyboardButton("Панель администратора", callback_data="nav:god"))
    elif menu == "inv":
        with db_lock, db() as c:
            items = c.execute(
                "SELECT item_key, qty FROM inventory WHERE user_id = ? AND qty > 0",
                (u["user_id"],),
            ).fetchall()
        lines = [
            f"Экипировано (одежда): {CLOTHES[u['clothes']][0]}",
            f"Экипировано (уход): {CARE[u['care']][0]}",
            f"Паспорт: {'Есть' if u['has_passport'] else 'Нет'} | Фото: {u['photos']} шт.",
        ]
        if u["has_passport"] or adm:
            kb.add(types.InlineKeyboardButton("Открыть паспорт", callback_data="nav:passport"))
        if adm:
            lines.append("Пропуск Главного: Да (эксклюзив Главного)")
        if items:
            lines.append("\nПредметы в сумке:")
            for row in items:
                k = row["item_key"]
                if k not in PERKS:
                    continue
                nm, _, _, _, desc = PERKS[k]
                lines.append(f"• {nm} — {row['qty']} шт. ({desc})")
                kb.add(types.InlineKeyboardButton(f"Использовать: {nm} ({row['qty']})", callback_data="use:" + k))
        else:
            lines.append("\nСумка расходников пока пуста — загляни в «Ништяки и бонус дня».")
        txt = pref + "\n".join(lines)
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "passport":
        if not (u["has_passport"] or adm):
            txt = f"{pref}Паспорта пока нет — сделайте 2 фото в фотостудии и оформите его в МФЦ."
        else:
            uname_txt = f"@{u['username']}" if u["username"] else f"id{u['user_id']}"
            status_txt = "Главный и гражданин" if adm else "Гражданин"
            txt = (
                f"{pref}ПАСПОРТ\n"
                f"Страна: {COUNTRY_NAME}\n"
                f"Статус: {status_txt} ({uname_txt})\n"
                f"Город: {CAPITAL_NAME}"
            )
        kb.add(types.InlineKeyboardButton("Назад в инвентарь", callback_data="nav:inv"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "perks":
        left = max(0, int(u["cd_bonus"] - time.time()))
        bonus_lbl = "Забрать ежедневный бонус" if left == 0 else f"Бонус дня через {fmt_sec(left)}"
        txt = f"{pref}Ништяки (купленные расходники падают в Инвентарь). Серия бонусов: {u['streak']} дн."
        kb.add(types.InlineKeyboardButton(bonus_lbl, callback_data="act:daily_bonus"))
        for pk, (nm, pr, _, _, desc) in PERKS.items():
            kb.add(types.InlineKeyboardButton(f"{nm} ({pr} солн. — {desc})", callback_data="act:buy_perk:" + pk))
        kb.add(types.InlineKeyboardButton("Открыть инвентарь", callback_data="nav:inv"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "casino":
        tr = int(state_val("treasury"))
        txt = (
            f"{pref}Казино Солнцеграда\n"
            f"Баланс: {u['money']} солн. | Казна ЦБ: {tr}\n"
            f"Шанс 40% на выигрыш x1.5 (налог 10% с выигрыша в казну), 60% проигрыш. Своя ставка: до 50000."
        )
        for bet in (250, 500, 1000, 2500):
            kb.add(types.InlineKeyboardButton(f"Ставка {bet} солнышек", callback_data=f"act:casino:{bet}"))
        kb.add(types.InlineKeyboardButton("Своя ставка (до 50000)", callback_data="inp:casino_custom"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "admin" and adm:
        tr = int(state_val("treasury"))
        dm = int(state_val("ded_moroz_fund"))
        with db_lock, db() as c:
            total_users = c.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        txt = (
            f"{pref}Пульт Главного\n"
            f"Казна ЦБ (из налогов 10%): {tr} солнышек\n"
            f"🎅 Фонд Деда Мороза: {dm} солнышек\n"
            f"Игроков в базе: {total_users}\n"
            f"Курс котоллара: {state_val('kotollar_rate'):.2f}"
        )
        kb.add(types.InlineKeyboardButton("🎅 Окно Деда Мороза", callback_data="nav:ded_moroz"))
        kb.add(types.InlineKeyboardButton("Вывести из казны ЦБ себе", callback_data="inp:admin_mint"))
        kb.add(types.InlineKeyboardButton("Выдать игроку солнышки из казны", callback_data="inp:admin_grant"))
        kb.add(types.InlineKeyboardButton("Выдать игроку честь", callback_data="inp:admin_honor"))
        kb.add(types.InlineKeyboardButton("Выдать кейс удачи игроку", callback_data="inp:admin_case"))
        kb.add(types.InlineKeyboardButton("Лидерборд (честь)", callback_data="nav:top"))
        kb.add(types.InlineKeyboardButton("Лидерборд (деньги и кредиты)", callback_data="nav:fin_top"))
        kb.add(types.InlineKeyboardButton("Панель администратора", callback_data="nav:god"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "ded_moroz" and adm:
        tr = int(state_val("treasury"))
        dm = int(state_val("ded_moroz_fund"))
        with db_lock, db() as c:
            active_cnt = c.execute("SELECT COUNT(*) AS cnt FROM users WHERE disqualified = 0").fetchone()["cnt"]
        per_player = (dm // active_cnt) if active_cnt > 0 else 0
        txt = (
            f"{pref}🎅 Окно Деда Мороза (секретный пульт Главного)\n"
            f"Фонд Деда Мороза: {dm} солнышек\n"
            f"Казна ЦБ: {tr} солнышек\n"
            f"Активных граждан: {active_cnt} (по {per_player} солн. каждому при раздаче)"
        )
        kb.add(types.InlineKeyboardButton("Пополнить фонд из казны ЦБ", callback_data="inp:dm_from_treasury"))
        kb.add(types.InlineKeyboardButton("Пополнить фонд из воздуха", callback_data="inp:dm_from_air"))
        kb.add(types.InlineKeyboardButton("🎁 Раздать фонд поровну всем игрокам", callback_data="act:dm_distribute"))
        kb.add(types.InlineKeyboardButton("Назад в пульт", callback_data="nav:admin"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "god" and adm:
        rate = state_val("kotollar_rate")
        txt = (
            f"{pref}Панель администратора (выдача и списание из воздуха, работает и на тебя самого)\n"
            f"Текущий курс котоллара: {rate:.2f}"
        )
        kb.add(types.InlineKeyboardButton("Выдать солнышки из воздуха", callback_data="inp:god_money"))
        kb.add(types.InlineKeyboardButton("Принудительно списать солнышки", callback_data="inp:god_take_money"))
        kb.add(types.InlineKeyboardButton("Выдать котоллары из воздуха", callback_data="inp:god_kot"))
        kb.add(types.InlineKeyboardButton("Выдать честь из воздуха", callback_data="inp:god_honor"))
        kb.add(types.InlineKeyboardButton("Выдать кейсы из воздуха", callback_data="inp:god_cases"))
        kb.add(types.InlineKeyboardButton("Закрыть любой кредит по #ID", callback_data="inp:god_close_loan"))
        kb.add(types.InlineKeyboardButton("Снять варны и бан игрока", callback_data="inp:god_unban"))
        kb.add(types.InlineKeyboardButton("Котоллар дороже (+25%)", callback_data="act:god_rate:up"))
        kb.add(types.InlineKeyboardButton("Котоллар дешевле (-25%)", callback_data="act:god_rate:down"))
        kb.add(types.InlineKeyboardButton("Событие: Валюта слабеет (x3)", callback_data="act:god_event:weak"))
        kb.add(types.InlineKeyboardButton("Событие: Котоллар рухнул (/4)", callback_data="act:god_event:crash"))
        kb.add(types.InlineKeyboardButton("⚠️ ВАЙП БАЗЫ ДАННЫХ", callback_data="act:god_wipe"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "top" and adm:
        with db_lock, db() as c:
            rows = c.execute(
                "SELECT username, user_id, honor, money FROM users ORDER BY honor DESC LIMIT 15"
            ).fetchall()
        lines = []
        for idx, r in enumerate(rows, 1):
            who = "@" + r["username"] if r["username"] else f"id{r['user_id']}"
            lines.append(f"{idx}. {who} — честь {r['honor']} | солн. {r['money']}")
        txt = pref + "Лидерборд по чести:\n" + ("\n".join(lines) if lines else "Пусто")
        kb.add(types.InlineKeyboardButton("Назад в пульт", callback_data="nav:admin"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "fin_top" and adm:
        rate = state_val("kotollar_rate")
        with db_lock, db() as c:
            rows = c.execute(
                "SELECT u.user_id, u.username, u.money, u.kotollars, "
                "COUNT(l.id) AS loan_cnt, COALESCE(SUM(l.remaining), 0) AS loan_sum "
                "FROM users u LEFT JOIN loans l ON l.user_id = u.user_id "
                "GROUP BY u.user_id "
                "ORDER BY (u.money + u.kotollars * ?) DESC LIMIT 15",
                (rate,),
            ).fetchall()
        lines = []
        for idx, r in enumerate(rows, 1):
            who = "@" + r["username"] if r["username"] else f"id{r['user_id']}"
            kot_val = int(round(r["kotollars"] * rate))
            lines.append(
                f"{idx}. {who} | солн.: {r['money']} | кот.: {r['kotollars']:.2f} (~{kot_val}) "
                f"| кредитов: {r['loan_cnt']} (долг {r['loan_sum']:.0f})"
            )
        txt = pref + f"Лидерборд по деньгам и кредитам (курс {rate:.2f}):\n" + (
            "\n".join(lines) if lines else "Пусто"
        )
        kb.add(types.InlineKeyboardButton("Назад в пульт", callback_data="nav:admin"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "photo":
        txt = f"{pref}Фотостудия. Фото: {u['photos']} шт. (200 за 1 шт., нужно 2 = 400)."
        kb.add(types.InlineKeyboardButton("Сделать 2 фото на паспорт (400)", callback_data="act:photo_pass"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "mfc":
        txt = f"{pref}МФЦ ({CAPITAL_NAME}). Фото: {u['photos']} шт. Награда за первый паспорт: +3000 солн. и +100 чести."
        kb.add(types.InlineKeyboardButton("Оформить паспорт (1000 + 2 фото)", callback_data="act:make_pass"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "bank":
        rate = state_val("kotollar_rate")
        tr = int(state_val("treasury"))
        dm = int(state_val("ded_moroz_fund"))
        txt = (
            f"{pref}Банк ({COUNTRY_NAME})\n"
            f"Баланс: {u['money']} | Котоллары: {u['kotollars']:.2f}\n"
            f"Курс котоллара: {rate:.2f} | Казна ЦБ: {tr}\n"
            f"🎅 Новогодний фонд Деда Мороза: {dm} солн."
        )
        kb.add(types.InlineKeyboardButton("🎅 Пожертвовать Деду Морозу (честь +50%)", callback_data="inp:donate_dm"))
        kb.add(types.InlineKeyboardButton("Перевести солнышки игроку", callback_data="inp:transfer"))
        kb.add(types.InlineKeyboardButton("Диаграмма: цена котоллара", callback_data="nav:rate_chart"))
        kb.add(types.InlineKeyboardButton("Оформить кредит", callback_data="nav:loan_take"))
        kb.add(types.InlineKeyboardButton("Активные кредиты", callback_data="nav:loan_list"))
        kb.add(types.InlineKeyboardButton("Купить котоллары", callback_data="inp:buy_kot"))
        kb.add(types.InlineKeyboardButton("Продать котоллары", callback_data="inp:sell_kot"))
        kb.add(types.InlineKeyboardButton("Благотворительность (1000 = +120 чести)", callback_data="act:donate"))
        if adm:
            kb.add(types.InlineKeyboardButton("Вывести из казны ЦБ", callback_data="inp:admin_mint"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "rate_chart":
        txt = f"{pref}Диаграмма цены котоллара (последние значения):\n{build_rate_chart()}"
        kb.add(types.InlineKeyboardButton("Назад в банк", callback_data="nav:bank"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "loan_take":
        txt = f"{pref}Кредит: макс. 2 активных, 2% каждые 2 дня, срок 20 дней, комиссия 10% в казну."
        for amt in (5000, 10000, 20000, 30000):
            kb.add(types.InlineKeyboardButton(f"Взять {amt} солнышек", callback_data=f"act:loan:{amt}"))
        kb.add(types.InlineKeyboardButton("Назад в банк", callback_data="nav:bank"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "loan_list":
        with db_lock, db() as c:
            loans = c.execute("SELECT * FROM loans WHERE user_id = ?", (u["user_id"],)).fetchall()
        if not loans:
            txt = f"{pref}Активных кредитов нет."
        else:
            txt = pref + "Активные кредиты:\n" + "\n".join(f"#{ln['id']}: {ln['remaining']:.2f}" for ln in loans)
            for ln in loans:
                for p in ("1000", "3000", "5000", "all"):
                    lbl = "Всё" if p == "all" else p
                    kb.add(types.InlineKeyboardButton(f"#{ln['id']}: {lbl}", callback_data=f"act:pay:{ln['id']}:{p}"))
        kb.add(types.InlineKeyboardButton("Назад в банк", callback_data="nav:bank"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "mall":
        txt = f"{pref}Торговый центр (предметы экипировки в каждой категории не стакаются)."
        kb.add(types.InlineKeyboardButton("Магазин одежды", callback_data="nav:clothes"))
        kb.add(types.InlineKeyboardButton("Магазин косметики и ухода", callback_data="nav:care"))
        kb.add(types.InlineKeyboardButton("Фудкорт (-450, -30 чести, +180 HP, кд 6 ч)", callback_data="act:food"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "clothes":
        txt = f"{pref}Магазин одежды. Сейчас: {CLOTHES[u['clothes']][0]}."
        for cid in ("mid", "suit", "custom"):
            it = CLOTHES[cid]
            kb.add(
                types.InlineKeyboardButton(
                    f"{it[0]} ({it[1]}, +{it[2]} HP, +{it[4]} чести/д)",
                    callback_data="act:clothes:" + cid,
                )
            )
        kb.add(types.InlineKeyboardButton("Назад в ТЦ", callback_data="nav:mall"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "care":
        txt = f"{pref}Косметика и уход. Сейчас: {CARE[u['care']][0]}."
        for cid, it in CARE.items():
            if cid != "none":
                kb.add(
                    types.InlineKeyboardButton(
                        f"{it[0]} ({it[1]}, +{it[2]} чести/д)",
                        callback_data="act:care:" + cid,
                    )
                )
        kb.add(types.InlineKeyboardButton("Назад в ТЦ", callback_data="nav:mall"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "job":
        txt = f"{pref}Офис работ ({CAPITAL_NAME}). Налог 10% со всех выплат идёт в казну ЦБ."
        kb.add(types.InlineKeyboardButton("Подработка", callback_data="nav:part_time"))
        kb.add(types.InlineKeyboardButton("Официальная работа", callback_data="nav:official_jobs"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "part_time":
        now = time.time()
        lines = [f"{pref}Подработки (налог 10% в казну ЦБ):"]
        for jid, it in JOBS.items():
            left = 0 if adm else max(0, int(u["cd_" + jid] - now))
            cd_status = "готово" if left == 0 else f"КД {fmt_sec(left)}"
            lines.append(
                f"• {it[0]}: +{it[1]} солн., честь {it[2]:+d}, -{it[3]} HP | КД {fmt_sec(it[4])} ({cd_status})"
            )
            kb.add(types.InlineKeyboardButton(f"{it[0]} (+{it[1]}, {cd_status})", callback_data="act:job:" + jid))
        txt = "\n".join(lines)
        kb.add(types.InlineKeyboardButton("Назад в офис", callback_data="nav:job"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "official_jobs":
        now = time.time()
        lines = [f"{pref}Официальная работа (нужна высокая честь, налог 10% в казну ЦБ):"]
        for ojid, (nm, req_hon, pay, dhon, dhp, cd) in OFFICIAL_JOBS.items():
            left = 0 if adm else max(0, int(u["cd_" + ojid] - now))
            cd_status = "готово" if left == 0 else f"КД {fmt_sec(left)}"
            lock_txt = "" if (adm or u["honor"] >= req_hon) else f" [нужно {req_hon} чести]"
            lines.append(
                f"• {nm}: от {req_hon} чести | +{pay} солн., +{dhon} чести, -{dhp} HP | КД {fmt_sec(cd)} ({cd_status})"
            )
            kb.add(types.InlineKeyboardButton(f"{nm} (+{pay}, {cd_status}){lock_txt}", callback_data="act:ojob:" + ojid))
        txt = "\n".join(lines)
        kb.add(types.InlineKeyboardButton("Назад в офис", callback_data="nav:job"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    elif menu == "dorm":
        txt = f"{pref}Общага: +100 HP моментально за 400 солнышек."
        kb.add(types.InlineKeyboardButton("Отдохнуть в общаге (-400, +100 HP)", callback_data="act:dorm"))
        kb.add(types.InlineKeyboardButton("В главное меню", callback_data="nav:main"))
    else:
        return show_menu(chat_id, msg_id, tg_user, "main", note)
    safe_send(chat_id, msg_id, txt, kb)

def run_action(tg_user, act, payload):
    u = get_user(tg_user)
    uid = u["user_id"]
    adm = uid == ADMIN_ID
    now = time.time()
    msg = "Действие выполнено"
    with db_lock, db() as c:
        if act == "travel":
            if not adm:
                if not u["has_passport"] and payload not in ("photo", "mfc", "station"):
                    return "Действие невозможно: нужен паспорт."
                if payload == "mfc" and not u["has_passport"] and u["photos"] < 2:
                    return "Действие невозможно: нужно 2 фото из фотостудии."
            c.execute("UPDATE users SET location = ? WHERE user_id = ?", (payload, uid))
        elif act == "photo_pass":
            if u["money"] < 400:
                return "Действие невозможно: нужно 400 солнышек."
            c.execute(
                "UPDATE users SET money = money - 400, photos = photos + 2, quest_stage = MAX(quest_stage, 1) "
                "WHERE user_id = ?",
                (uid,),
            )
        elif act == "make_pass":
            if u["has_passport"] or u["photos"] < 2 or u["money"] < 1000:
                return "Действие невозможно: нужно 1000 солнышек и 2 фото."
            bm = 3000 if u["quest_stage"] < 3 else 0
            nh = u["honor"] + (100 if u["quest_stage"] < 3 else 0)
            c.execute(
                "UPDATE users SET money = money - 1000 + ?, photos = MAX(0, photos - 2), "
                "has_passport = 1, quest_stage = 3, honor = ?, max_honor = MAX(max_honor, ?) "
                "WHERE user_id = ?",
                (bm, nh, nh, uid),
            )
        elif act == "buy_biz":
            if payload not in BUSINESSES:
                return "Действие невозможно."
            nm, price, inc = BUSINESSES[payload]
            cur_cnt = u.get(payload) or 0
            if cur_cnt >= MAX_BIZ_PER_TYPE:
                return f"Достигнут лимит: не более {MAX_BIZ_PER_TYPE} бизнесов этого типа!"
            if u["money"] < price:
                return f"Недостаточно солнышек: нужно {price}."
            new_last = u.get("last_biz_collect") or 0
            if new_last <= 0:
                new_last = now
            c.execute(
                f"UPDATE users SET money = money - ?, {payload} = {payload} + 1, last_biz_collect = ? "
                "WHERE user_id = ?",
                (price, new_last, uid),
            )
            msg = f"Куплено предприятие «{nm}» ({cur_cnt + 1}/{MAX_BIZ_PER_TYPE})! Доход +{inc} солн./ч."
        elif act == "collect_biz":
            gross, tax, net, hourly = calc_biz_income(u)
            if hourly <= 0:
                return "У вас пока нет бизнесов."
            if net <= 0:
                return "Прибыль ещё не накопилась — подождите немного."
            c.execute(
                "UPDATE users SET money = money + ?, last_biz_collect = ? WHERE user_id = ?",
                (net, now, uid),
            )
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
            msg = f"Прибыль с бизнесов собрана: +{net} солн. (налог {tax} солн. ушёл в казну ЦБ)."
        elif act == "donate_dm":
            amt = int(payload)
            if amt < 2 or u["money"] < amt:
                return "Действие невозможно: проверьте баланс (минимум 2 солнышка)."
            hon_gain = amt // 2
            nh = u["honor"] + hon_gain
            c.execute(
                "UPDATE users SET money = money - ?, honor = ?, max_honor = MAX(max_honor, ?) WHERE user_id = ?",
                (amt, nh, nh, uid),
            )
            c.execute("UPDATE state SET v = v + ? WHERE k = 'ded_moroz_fund'", (float(amt),))
            msg = f"🎅 Вы пожертвовали {amt} солн. Деду Морозу и получили +{hon_gain} чести!"
        elif act == "dm_from_treasury":
            amt = int(payload)
            tr = c.execute("SELECT v FROM state WHERE k = 'treasury'").fetchone()["v"]
            if not adm or amt <= 0 or amt > tr:
                return f"Невозможно: в казне ЦБ только {int(tr)} солнышек."
            c.execute("UPDATE state SET v = v - ? WHERE k = 'treasury'", (float(amt),))
            c.execute("UPDATE state SET v = v + ? WHERE k = 'ded_moroz_fund'", (float(amt),))
            msg = f"🎅 В фонд Деда Мороза переведено {amt} солн. из казны ЦБ."
        elif act == "dm_from_air":
            amt = int(payload)
            if not adm or amt <= 0:
                return "Сумма должна быть больше 0."
            c.execute("UPDATE state SET v = v + ? WHERE k = 'ded_moroz_fund'", (float(amt),))
            msg = f"🎅 В фонд Деда Мороза добавлено {amt} солн. из воздуха."
        elif act == "dm_distribute":
            if not adm:
                return "Действие невозможно."
            dm = int(c.execute("SELECT v FROM state WHERE k = 'ded_moroz_fund'").fetchone()["v"])
            players = c.execute("SELECT user_id FROM users WHERE disqualified = 0").fetchall()
            if not players or dm < len(players):
                return f"Недостаточно средств в фонде ({dm} солн.) для раздачи {len(players)} игрокам."
            share = dm // len(players)
            rem = dm - share * len(players)
            c.execute("UPDATE users SET money = money + ? WHERE disqualified = 0", (share,))
            c.execute("UPDATE state SET v = ? WHERE k = 'ded_moroz_fund'", (float(rem),))
            for p in players:
                try:
                    bot.send_message(
                        p["user_id"],
                        f"🎅 С Новым годом от Деда Мороза Республики Подсолнухов!\n"
                        f"Вам начислен праздничный подарок: +{share} солнышек!",
                    )
                except Exception:
                    pass
            msg = f"🎅 Фонд распределён! {len(players)} граждан получили по {share} солнышек (остаток {rem})."
        elif act == "god_wipe":
            if not adm:
                return "Действие невозможно."
            c.execute("DELETE FROM users")
            c.execute("DELETE FROM inventory")
            c.execute("DELETE FROM loans")
            c.execute("DELETE FROM rate_history")
            c.execute("DELETE FROM banned_users")
            c.execute("UPDATE state SET v = 0 WHERE k = 'treasury'")
            c.execute("UPDATE state SET v = 0 WHERE k = 'ded_moroz_fund'")
            c.execute("UPDATE state SET v = 50 WHERE k = 'kotollar_rate'")
            c.execute("UPDATE state SET v = ? WHERE k = 'rate_updated_at'", (now,))
            record_rate(c, 50.0, now)
            uname = (tg_user.username or "").lower()
            c.execute(
                "INSERT INTO users (user_id, username, has_passport, quest_stage, vip_perk, last_daily) "
                "VALUES (?, ?, 1, 3, 1, ?)",
                (ADMIN_ID, uname, now),
            )
            add_item(c, ADMIN_ID, "case", 2)
            add_item(c, ADMIN_ID, "tea", 2)
            msg = "⚠️ Полный вайп базы данных выполнен! Все игроки, бизнесы, кредиты и казна сброшены."
        elif act == "daily_bonus":
            if now < u["cd_bonus"]:
                return f"Бонус дня доступен через {fmt_sec(u['cd_bonus'] - now)}."
            streak = u["streak"] + 1 if now - u["cd_bonus"] < 172800 else 1
            reward = min(2000, 400 + streak * 150)
            c.execute(
                "UPDATE users SET money = money + ?, streak = ?, cd_bonus = ? WHERE user_id = ?",
                (reward, streak, now + 86400, uid),
            )
            add_item(c, uid, "case" if streak % 3 == 0 else "coffee", 1)
            extra = "кейс удачи" if streak % 3 == 0 else "эспрессо Подсолнуха"
            msg = f"Бонус дня (серия {streak}): +{reward} солнышек и {extra} в инвентарь!"
        elif act == "buy_perk":
            if payload not in PERKS:
                return "Действие невозможно."
            nm, pr, _, _, _ = PERKS[payload]
            if u["money"] < pr:
                return f"Действие невозможно: нужно {pr} солнышек."
            tax = int(round(pr * 0.1))
            c.execute("UPDATE users SET money = money - ? WHERE user_id = ?", (pr, uid))
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
            add_item(c, uid, payload, 1)
            msg = f"Куплено: {nm} (-{pr} солн., налог {tax} в казну) — предмет в инвентаре."
        elif act == "use_item":
            if payload not in PERKS:
                return "Этот предмет нельзя использовать."
            row = c.execute(
                "SELECT qty FROM inventory WHERE user_id = ? AND item_key = ?",
                (uid, payload),
            ).fetchone()
            if not row or row["qty"] <= 0:
                return "Этого предмета нет в инвентаре."
            c.execute(
                "UPDATE inventory SET qty = qty - 1 WHERE user_id = ? AND item_key = ?",
                (uid, payload),
            )
            nm, _, kind, val, _ = PERKS[payload]
            if kind == "hp":
                c.execute("UPDATE users SET hp = ? WHERE user_id = ?", (min(max_hp(u), u["hp"] + val), uid))
                msg = f"Использовано «{nm}»: восстановлено здоровье."
            elif kind == "honor":
                nh = u["honor"] + val
                c.execute(
                    "UPDATE users SET honor = ?, max_honor = MAX(max_honor, ?) WHERE user_id = ?",
                    (nh, nh, uid),
                )
                msg = f"Использовано «{nm}»: +{val} чести."
            elif kind == "case":
                gross = random.choice([500, 800, 1200, 2000, 4500])
                tax = int(round(gross * 0.1))
                net = gross - tax
                c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (net, uid))
                c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
                msg = f"Из кейса удачи выпало {gross} солн. (налог {tax} в казну, на руки +{net})."
        elif act == "casino":
            bet = int(payload)
            if bet <= 0 or bet > 50000:
                return "Действие невозможно: ставка должна быть от 1 до 50000 солнышек."
            if u["money"] < bet:
                return f"Действие невозможно: нужно {bet} солнышек."
            c.execute("UPDATE users SET money = money - ? WHERE user_id = ?", (bet, uid))
            if random.random() < 0.40:
                gross = int(round(bet * 1.5))
                tax = int(round(gross * 0.1))
                net = gross - tax
                c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (net, uid))
                c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
                msg = f"Победа в казино! Выигрыш {gross} солн. (налог {tax} в казну, на руки {net})."
            else:
                c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(bet),))
                msg = f"Проигрыш в казино: -{bet} солнышек (ставка ушла в казну ЦБ)."
        elif act == "transfer":
            t_uname, amt = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if amt <= 0 or not target or target["user_id"] == uid or u["money"] < amt:
                return "Действие невозможно."
            tax = int(round(amt * 0.1))
            c.execute("UPDATE users SET money = money - ? WHERE user_id = ?", (amt, uid))
            c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (amt - tax, target["user_id"]))
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
            msg = f"Переведено {amt - tax} солн. игроку @{target['username']} (налог {tax} в казну ЦБ)."
        elif act == "loan":
            amt = int(payload)
            lim = 30000 if u["honor"] >= 500 else (20000 if u["honor"] >= 300 else (10000 if u["honor"] >= 100 else 0))
            cnt = c.execute("SELECT COUNT(*) AS cnt FROM loans WHERE user_id = ?", (uid,)).fetchone()["cnt"]
            if not adm and (cnt >= 2 or amt > lim):
                return "Действие невозможно: лимит кредитов или чести."
            tax = int(round(amt * 0.1))
            c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (amt - tax, uid))
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
            c.execute(
                "INSERT INTO loans (user_id, remaining, created_at, last_interest, last_overdue) "
                "VALUES (?, ?, ?, ?, ?)",
                (uid, float(amt), now, now, now + 1728000),
            )
        elif act == "pay_loan":
            lid, raw = payload
            ln = c.execute("SELECT * FROM loans WHERE id = ? AND user_id = ?", (lid, uid)).fetchone()
            if not ln:
                return "Кредит не найден."
            rem_int = int(round(ln["remaining"]))
            pay = rem_int if raw == "all" else min(rem_int, int(raw))
            if pay <= 0 or u["money"] < pay:
                return "Действие невозможно."
            c.execute("UPDATE users SET money = money - ? WHERE user_id = ?", (pay, uid))
            if ln["remaining"] - pay <= 0.5:
                c.execute("DELETE FROM loans WHERE id = ?", (ln["id"],))
            else:
                c.execute("UPDATE loans SET remaining = remaining - ? WHERE id = ?", (pay, ln["id"]))
        elif act == "buy_kot":
            sol = int(payload)
            if sol <= 0 or u["money"] < sol:
                return "Действие невозможно."
            rate = c.execute("SELECT v FROM state WHERE k = 'kotollar_rate'").fetchone()["v"]
            tax = int(round(sol * 0.1))
            c.execute(
                "UPDATE users SET money = money - ?, kotollars = kotollars + ? WHERE user_id = ?",
                (sol, (sol - tax) / rate, uid),
            )
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
        elif act == "sell_kot":
            kot = float(payload)
            if kot <= 0 or u["kotollars"] < kot:
                return "Действие невозможно."
            rate = c.execute("SELECT v FROM state WHERE k = 'kotollar_rate'").fetchone()["v"]
            gross = kot * rate
            tax = gross * 0.1
            c.execute(
                "UPDATE users SET kotollars = MAX(0, kotollars - ?), money = money + ? WHERE user_id = ?",
                (kot, int(round(gross - tax)), uid),
            )
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
        elif act == "donate":
            if u["money"] < 1000:
                return "Действие невозможно."
            nh = u["honor"] + 120
            c.execute(
                "UPDATE users SET money = money - 1000, honor = ?, max_honor = MAX(max_honor, ?) WHERE user_id = ?",
                (nh, nh, uid),
            )
            c.execute("UPDATE state SET v = v + 100 WHERE k = 'treasury'")
        elif act == "admin_mint":
            amt = int(payload)
            tr = c.execute("SELECT v FROM state WHERE k = 'treasury'").fetchone()["v"]
            if not adm or amt <= 0 or amt > tr:
                return f"Действие невозможно: в казне ЦБ только {int(tr)} солнышек."
            c.execute("UPDATE state SET v = v - ? WHERE k = 'treasury'", (float(amt),))
            c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (amt, uid))
        elif act == "admin_grant":
            t_uname, amt = payload
            tr = c.execute("SELECT v FROM state WHERE k = 'treasury'").fetchone()["v"]
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or amt <= 0 or amt > tr:
                return f"Действие невозможно (казны ЦБ: {int(tr)})."
            c.execute("UPDATE state SET v = v - ? WHERE k = 'treasury'", (float(amt),))
            c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (amt, target["user_id"]))
        elif act == "admin_honor":
            t_uname, amt = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or amt == 0:
                return "Действие невозможно: игрок не найден или сумма равна 0."
            nh = max(0, target["honor"] + amt)
            c.execute(
                "UPDATE users SET honor = ?, max_honor = MAX(max_honor, ?) WHERE user_id = ?",
                (nh, nh, target["user_id"]),
            )
            msg = f"Честь игрока @{target['username']} изменена на {amt:+d} (теперь {nh})."
        elif act == "admin_case":
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (payload.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target:
                return "Действие невозможно: игрок не найден."
            add_item(c, target["user_id"], "case", 1)
            msg = f"Кейс удачи выдан игроку @{target['username']}."
        elif act == "god_money":
            t_uname, amt = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or amt == 0:
                return "Действие невозможно: игрок не найден или сумма равна 0."
            c.execute("UPDATE users SET money = money + ? WHERE user_id = ?", (amt, target["user_id"]))
            msg = f"Панель администратора: игроку @{target['username']} начислено {amt:+d} солн. из воздуха."
        elif act == "god_take_money":
            t_uname, amt = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or amt <= 0:
                return "Действие невозможно: игрок не найден или сумма <= 0."
            c.execute("UPDATE users SET money = money - ? WHERE user_id = ?", (amt, target["user_id"]))
            msg = f"Панель администратора: у @{target['username']} принудительно списано {amt} солн."
        elif act == "god_kot":
            t_uname, amt = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or amt == 0:
                return "Действие невозможно: игрок не найден или сумма равна 0."
            c.execute(
                "UPDATE users SET kotollars = MAX(0, kotollars + ?) WHERE user_id = ?",
                (amt, target["user_id"]),
            )
            msg = f"Панель администратора: игроку @{target['username']} начислено {amt:+.2f} котолларов из воздуха."
        elif act == "god_honor":
            t_uname, amt = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or amt == 0:
                return "Действие невозможно: игрок не найден или сумма равна 0."
            nh = max(0, target["honor"] + amt)
            c.execute(
                "UPDATE users SET honor = ?, max_honor = MAX(max_honor, ?) WHERE user_id = ?",
                (nh, nh, target["user_id"]),
            )
            msg = f"Панель администратора: честь @{target['username']} изменена на {amt:+d} (теперь {nh})."
        elif act == "god_cases":
            t_uname, qty = payload
            target = c.execute(
                "SELECT * FROM users WHERE username = ?", (t_uname.lstrip("@").lower(),)
            ).fetchone()
            if not adm or not target or qty <= 0:
                return "Действие невозможно: игрок не найден или количество <= 0."
            add_item(c, target["user_id"], "case", qty)
            msg = f"Панель администратора: игроку @{target['username']} выдано {qty} кейсов удачи из воздуха."
        elif act == "god_close_loan":
            lid = int(payload)
            ln = c.execute("SELECT * FROM loans WHERE id = ?", (lid,)).fetchone()
            if not adm or not ln:
                return f"Кредит #{lid} не найден."
            c.execute("DELETE FROM loans WHERE id = ?", (lid,))
            msg = f"Панель администратора: кредит #{lid} закрыт без списаний и штрафов."
        elif act == "god_unban":
            if not adm:
                return "Действие невозможно."
            q = payload.strip().lstrip("@").lower()
            if q.isdigit():
                target_id = int(q)
                row = c.execute("SELECT username FROM users WHERE user_id = ?", (target_id,)).fetchone()
                label = f"@{row['username']}" if (row and row["username"]) else f"id{target_id}"
            else:
                row = c.execute("SELECT user_id, username FROM users WHERE username = ?", (q,)).fetchone()
                if not row:
                    return f"Игрок @{q} не найден в базе."
                target_id = row["user_id"]
                label = f"@{row['username']}"
            c.execute("DELETE FROM banned_users WHERE user_id = ?", (target_id,))
            spam_warns.pop(target_id, None)
            last_action_at.pop(target_id, None)
            msg = f"Панель администратора: бан и предупреждения за спам сняты с {label}."
        elif act == "god_rate":
            if not adm:
                return "Действие невозможно."
            cur_r = c.execute("SELECT v FROM state WHERE k = 'kotollar_rate'").fetchone()["v"]
            mult = 1.25 if payload == "up" else 0.75
            new_r = round(max(1.0, min(5000.0, cur_r * mult)), 2)
            c.execute("UPDATE state SET v = ? WHERE k = 'kotollar_rate'", (new_r,))
            record_rate(c, new_r, now)
            msg = f"Панель администратора: курс котоллара изменён с {cur_r:.2f} на {new_r:.2f}."
        elif act == "god_event":
            if not adm:
                return "Действие невозможно."
            cur_r = c.execute("SELECT v FROM state WHERE k = 'kotollar_rate'").fetchone()["v"]
            if payload == "weak":
                new_r = round(max(1.0, min(5000.0, cur_r * 3.0)), 2)
                msg = f"Событие «Валюта слабеет»: котоллар вырос в 3 раза ({cur_r:.2f} -> {new_r:.2f})."
            else:
                new_r = round(max(1.0, min(5000.0, cur_r / 4.0)), 2)
                msg = f"Событие «Котоллар рухнул»: котоллар упал в 4 раза ({cur_r:.2f} -> {new_r:.2f})."
            c.execute("UPDATE state SET v = ? WHERE k = 'kotollar_rate'", (new_r,))
            record_rate(c, new_r, now)
        elif act == "clothes":
            pr = CLOTHES[payload][1]
            if u["money"] < pr:
                return "Действие невозможно."
            tax = int(round(pr * 0.1))
            c.execute("UPDATE users SET money = money - ?, clothes = ? WHERE user_id = ?", (pr, payload, uid))
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
        elif act == "care":
            pr = CARE[payload][1]
            if u["money"] < pr:
                return "Действие невозможно."
            tax = int(round(pr * 0.1))
            c.execute("UPDATE users SET money = money - ?, care = ? WHERE user_id = ?", (pr, payload, uid))
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
        elif act == "food":
            if now < u["cd_food"] or u["money"] < 450 or u["honor"] < 30:
                return "Действие невозможно."
            c.execute(
                "UPDATE users SET money = money - 450, honor = MAX(0, honor - 30), hp = ?, cd_food = ? "
                "WHERE user_id = ?",
                (min(max_hp(u), u["hp"] + 180), now + 21600, uid),
            )
        elif act == "job":
            job = JOBS[payload]
            pay, dhon, dhp, cd = job[1], job[2], job[3], job[4]
            col = "cd_" + payload
            if not adm and now < u[col]:
                return f"Подработка на КД: осталось {fmt_sec(u[col] - now)}."
            if u["hp"] < dhp:
                return f"Действие невозможно: нужно минимум {dhp} HP."
            tax = int(round(pay * 0.1))
            nh = max(0, u["honor"] + dhon)
            c.execute(
                f"UPDATE users SET money = money + ?, honor = ?, max_honor = MAX(max_honor, ?), "
                f"hp = MAX(0, hp - ?), {col} = ? WHERE user_id = ?",
                (pay - tax, nh, nh, dhp, now + cd, uid),
            )
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
            msg = f"{job[0]}: +{pay - tax} солнышек (налог {tax} в казну), следующее КД {fmt_sec(cd)}."
        elif act == "ojob":
            nm, req_hon, pay, dhon, dhp, cd = OFFICIAL_JOBS[payload]
            col = "cd_" + payload
            if not adm and u["honor"] < req_hon:
                return f"Действие невозможно: для «{nm}» нужно минимум {req_hon} чести."
            if not adm and now < u[col]:
                return f"Официальная работа на КД: осталось {fmt_sec(u[col] - now)}."
            if u["hp"] < dhp:
                return f"Действие невозможно: нужно минимум {dhp} HP."
            tax = int(round(pay * 0.1))
            nh = max(0, u["honor"] + dhon)
            c.execute(
                f"UPDATE users SET money = money + ?, honor = ?, max_honor = MAX(max_honor, ?), "
                f"hp = MAX(0, hp - ?), {col} = ? WHERE user_id = ?",
                (pay - tax, nh, nh, dhp, now + cd, uid),
            )
            c.execute("UPDATE state SET v = v + ? WHERE k = 'treasury'", (float(tax),))
            msg = f"{nm}: +{pay - tax} солн. и +{dhon} чести (налог {tax} в казну), КД {fmt_sec(cd)}."
        elif act == "dorm":
            if u["money"] < 400:
                return "Действие невозможно."
            c.execute(
                "UPDATE users SET money = money - 400, hp = ? WHERE user_id = ?",
                (min(max_hp(u), u["hp"] + 100), uid),
            )
        else:
            return "Действие невозможно."
        c.commit()
    return msg

@bot.message_handler(commands=["start", "rp"])
def on_start(m):
    if check_spam(m.from_user.id, m.chat.id):
        return
    waiting_input.pop(m.from_user.id, None)
    show_menu(m.chat.id, None, m.from_user, "main")

@bot.message_handler(content_types=["text"])
def on_text(m):
    if check_spam(m.from_user.id, m.chat.id):
        return
    st = waiting_input.pop(m.from_user.id, None)
    if not st:
        return
    raw = m.text.strip()
    adm = m.from_user.id == ADMIN_ID
    if st == "casino_custom":
        if not raw.isdigit() or not (1 <= int(raw) <= 50000):
            bot.send_message(m.chat.id, "Действие невозможно: введите целую ставку от 1 до 50000.")
            return
        bet = int(raw)
        confirm(m.chat.id, None, m.from_user.id, f"Сыграть в казино на {bet} солнышек", "casino", bet, "casino")
    elif st == "donate_dm":
        if not raw.isdigit() or int(raw) < 2:
            bot.send_message(m.chat.id, "Введите целое число солнышек (минимум 2).")
            return
        amt = int(raw)
        confirm(
            m.chat.id,
            None,
            m.from_user.id,
            f"Пожертвовать {amt} солн. Деду Морозу (+{amt // 2} чести)",
            "donate_dm",
            amt,
            "bank",
        )
    elif st == "dm_from_treasury" and adm and raw.isdigit():
        amt = int(raw)
        confirm(
            m.chat.id,
            None,
            m.from_user.id,
            f"Перевести {amt} солн. из казны в фонд Деда Мороза",
            "dm_from_treasury",
            amt,
            "ded_moroz",
        )
    elif st == "dm_from_air" and adm and raw.isdigit():
        amt = int(raw)
        confirm(
            m.chat.id,
            None,
            m.from_user.id,
            f"Добавить {amt} солн. из воздуха в фонд Деда Мороза",
            "dm_from_air",
            amt,
            "ded_moroz",
        )
    elif st in ("transfer", "admin_grant"):
        parts = raw.split()
        if len(parts) != 2 or not parts[1].isdigit():
            bot.send_message(m.chat.id, "Действие невозможно: введите @username сумма.")
            return
        who, amt = parts[0], int(parts[1])
        label = (
            f"Перевести {amt} солнышек игроку {who}"
            if st == "transfer"
            else f"Выдать {amt} солнышек из казны игроку {who}"
        )
        back = "bank" if st == "transfer" else "admin"
        confirm(m.chat.id, None, m.from_user.id, label, st, (who, amt), back)
    elif st in ("admin_honor", "god_money", "god_take_money", "god_honor", "god_cases") and adm:
        parts = raw.split()
        if len(parts) != 2:
            bot.send_message(m.chat.id, "Действие невозможно: введите @username число.")
            return
        try:
            amt = int(parts[1])
        except ValueError:
            bot.send_message(m.chat.id, "Действие невозможно: нужно целое число.")
            return
        titles = {
            "admin_honor": f"Изменить честь игрока {parts[0]} на {amt:+d}",
            "god_money": f"Выдать {amt:+d} солн. из воздуха игроку {parts[0]}",
            "god_take_money": f"Принудительно списать {amt} солн. у игрока {parts[0]}",
            "god_honor": f"Изменить честь из воздуха игроку {parts[0]} на {amt:+d}",
            "god_cases": f"Выдать {amt} кейсов из воздуха игроку {parts[0]}",
        }
        back = "admin" if st == "admin_honor" else "god"
        confirm(m.chat.id, None, m.from_user.id, titles[st], st, (parts[0], amt), back)
    elif st == "god_kot" and adm:
        parts = raw.split()
        if len(parts) != 2:
            bot.send_message(m.chat.id, "Действие невозможно: введите @username количество.")
            return
        try:
            amt = float(parts[1].replace(",", "."))
        except ValueError:
            bot.send_message(m.chat.id, "Действие невозможно: введите число.")
            return
        confirm(
            m.chat.id,
            None,
            m.from_user.id,
            f"Выдать {amt:+.2f} котолларов из воздуха игроку {parts[0]}",
            "god_kot",
            (parts[0], amt),
            "god",
        )
    elif st == "god_close_loan" and adm and raw.lstrip("#").isdigit():
        lid = int(raw.lstrip("#"))
        confirm(m.chat.id, None, m.from_user.id, f"Закрыть кредит #{lid} без последствий", "god_close_loan", lid, "god")
    elif st == "god_unban" and adm:
        confirm(m.chat.id, None, m.from_user.id, f"Снять варны и бан с {raw}", "god_unban", raw, "god")
    elif st == "admin_case" and adm:
        confirm(m.chat.id, None, m.from_user.id, f"Выдать кейс удачи игроку {raw}", "admin_case", raw, "admin")
    elif st == "buy_kot" and raw.isdigit():
        confirm(m.chat.id, None, m.from_user.id, f"Купить котоллары на {raw} солнышек", "buy_kot", int(raw), "bank")
    elif st == "sell_kot":
        try:
            val = float(raw.replace(",", "."))
        except ValueError:
            bot.send_message(m.chat.id, "Действие невозможно: введите число.")
            return
        confirm(m.chat.id, None, m.from_user.id, f"Продать {val} котолларов", "sell_kot", val, "bank")
    elif st == "admin_mint" and adm and raw.isdigit():
        confirm(m.chat.id, None, m.from_user.id, f"Взять {raw} солнышек из казны ЦБ", "admin_mint", int(raw), "admin")
    else:
        bot.send_message(m.chat.id, "Действие невозможно: неверный ввод.")

@bot.callback_query_handler(func=lambda c: True)
def on_cb(call):
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass
    if check_spam(call.from_user.id, call.message.chat.id):
        return
    uid = call.from_user.id
    cid = call.message.chat.id
    mid = call.message.message_id
    d = call.data
    u = get_user(call.from_user)
    adm = uid == ADMIN_ID
    if d.startswith("cfm:"):
        item = pending.pop(d[4:], None)
        if item and item["uid"] == uid:
            note = run_action(call.from_user, item["act"], item["payload"])
            show_menu(cid, mid, call.from_user, item["back"], note)
    elif d.startswith("cnc:"):
        item = pending.pop(d[4:], None)
        if item and item["uid"] == uid:
            show_menu(cid, mid, call.from_user, item["back"], "Действие отменено")
    elif d.startswith("nav:"):
        show_menu(cid, mid, call.from_user, d[4:])
    elif d.startswith("use:"):
        note = run_action(call.from_user, "use_item", d[4:])
        show_menu(cid, mid, call.from_user, "inv", note)
    elif d.startswith("go:"):
        t = d[3:]
        if not adm and not u["has_passport"] and t not in ("photo", "mfc"):
            show_menu(cid, mid, call.from_user, "main", "Действие невозможно: нужен паспорт.")
        elif not adm and t == "mfc" and not u["has_passport"] and u["photos"] < 2:
            show_menu(cid, mid, call.from_user, "main", "Действие невозможно: нужно 2 фото.")
        else:
            note = run_action(call.from_user, "travel", t)
            show_menu(cid, mid, call.from_user, t, note)
    elif d.startswith("inp:"):
        k = d[4:]
        if (k.startswith("admin_") or k.startswith("god_") or k.startswith("dm_")) and not adm:
            show_menu(cid, mid, call.from_user, "main", "Действие невозможно.")
            return
        waiting_input[uid] = k
        prompts = {
            "casino_custom": "Введите свою ставку (целое число от 1 до 50000):",
            "donate_dm": "🎅 Введите сумму пожертвования Деду Морозу (честь = половина суммы):",
            "dm_from_treasury": "Введите сумму для перевода из казны ЦБ в фонд Деда Мороза:",
            "dm_from_air": "Введите сумму для пополнения фонда Деда Мороза из воздуха:",
            "transfer": "Введите в чат: @username сумма",
            "admin_grant": "Введите в чат: @username сумма",
            "admin_honor": "Введите в чат: @username количество (можно с минусом)",
            "admin_case": "Введите в чат: @username",
            "god_money": "Введите в чат: @username сумма (из воздуха, можно себе)",
            "god_take_money": "Введите в чат: @username сумма (принудительно спишется)",
            "god_kot": "Введите в чат: @username количество (из воздуха, можно себе)",
            "god_honor": "Введите в чат: @username количество (из воздуха, можно себе)",
            "god_cases": "Введите в чат: @username количество (из воздуха, можно себе)",
            "god_close_loan": "Введите #ID кредита для закрытия без последствий:",
            "god_unban": "Введите в чат @username или user_id игрока для снятия варнов и бана:",
            "buy_kot": "Введите сумму в солнышках:",
            "sell_kot": "Введите количество котолларов:",
            "admin_mint": "Введите сумму для вывода из казны ЦБ:",
        }
        bot.send_message(cid, prompts[k])
    elif d == "act:daily_bonus":
        note = run_action(call.from_user, "daily_bonus", None)
        show_menu(cid, mid, call.from_user, "perks", note)
    elif d.startswith("act:buy_perk:"):
        pk = d.split(":")[2]
        if pk not in PERKS:
            show_menu(cid, mid, call.from_user, "perks", "Действие невозможно.")
            return
        confirm(cid, mid, uid, f"Купить {PERKS[pk][0]} ({PERKS[pk][1]})", "buy_perk", pk, "perks")
    elif d == "act:biz_max":
        show_menu(cid, mid, call.from_user, "biz", f"Достигнут лимит: максимум {MAX_BIZ_PER_TYPE} бизнеса этого типа.")
    elif d.startswith("act:buy_biz:"):
        bk = d.split(":")[2]
        if bk not in BUSINESSES:
            return
        nm, pr, _ = BUSINESSES[bk]
        confirm(cid, mid, uid, f"Купить бизнес «{nm}» за {pr} солнышек", "buy_biz", bk, "biz")
    elif d == "act:collect_biz":
        note = run_action(call.from_user, "collect_biz", None)
        show_menu(cid, mid, call.from_user, "biz", note)
    elif d == "act:dm_distribute" and adm:
        confirm(cid, mid, uid, "Раздать весь фонд Деда Мороза поровну всем игрокам", "dm_distribute", None, "ded_moroz")
    elif d == "act:god_wipe" and adm:
        confirm(cid, mid, uid, "ПОЛНОСТЬЮ ОБНУЛИТЬ ВСЮ БАЗУ ДАННЫХ (ВАЙП)", "god_wipe", None, "god")
    elif d.startswith("act:casino:"):
        bet = int(d.split(":")[2])
        confirm(cid, mid, uid, f"Сыграть в казино на {bet} солнышек", "casino", bet, "casino")
    elif d.startswith("act:god_rate:") and adm:
        direction = d.split(":")[2]
        lbl = "Поднять курс котоллара (+25%)" if direction == "up" else "Снизить курс котоллара (-25%)"
        confirm(cid, mid, uid, lbl, "god_rate", direction, "god")
    elif d.startswith("act:god_event:") and adm:
        ev = d.split(":")[2]
        lbl = "Запустить «Валюта слабеет» (x3)" if ev == "weak" else "Запустить «Котоллар рухнул» (/4)"
        confirm(cid, mid, uid, lbl, "god_event", ev, "god")
    elif d == "act:photo_pass":
        confirm(cid, mid, uid, "Сделать 2 фото на паспорт (400)", "photo_pass", None, "photo")
    elif d == "act:make_pass":
        confirm(cid, mid, uid, "Оформить паспорт (1000 + 2 фото)", "make_pass", None, "mfc")
    elif d == "act:donate":
        confirm(cid, mid, uid, "Пожертвовать 1000 солнышек", "donate", None, "bank")
    elif d.startswith("act:loan:"):
        amt = int(d.split(":")[2])
        confirm(cid, mid, uid, f"Оформить кредит на {amt}", "loan", amt, "bank")
    elif d.startswith("act:pay:"):
        sp = d.split(":")
        lid, p = int(sp[2]), sp[3]
        confirm(cid, mid, uid, f"Оплатить кредит #{lid} ({p})", "pay_loan", (lid, p), "loan_list")
    elif d.startswith("act:clothes:"):
        k = d.split(":")[2]
        confirm(cid, mid, uid, "Купить " + CLOTHES[k][0], "clothes", k, "clothes")
    elif d.startswith("act:care:"):
        k = d.split(":")[2]
        confirm(cid, mid, uid, "Купить " + CARE[k][0], "care", k, "care")
    elif d == "act:food":
        confirm(cid, mid, uid, "Поесть на фудкорте (450)", "food", None, "mall")
    elif d.startswith("act:job:"):
        k = d.split(":")[2]
        confirm(cid, mid, uid, JOBS[k][0], "job", k, "part_time")
    elif d.startswith("act:ojob:"):
        k = d.split(":")[2]
        confirm(cid, mid, uid, OFFICIAL_JOBS[k][0], "ojob", k, "official_jobs")
    elif d == "act:dorm":
        confirm(cid, mid, uid, "Отдохнуть в общаге (400)", "dorm", None, "dorm")

threading.Thread(target=start_http, daemon=True).start()
init_db()
print("РП-бот запущен!")
while True:
    try:
        bot.infinity_polling(timeout=20, long_polling_timeout=20)
    except Exception as e:
        print("Переподключение:", e)
        time.sleep(3)
