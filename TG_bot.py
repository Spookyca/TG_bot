import telebot
from telebot import types
import sqlite3
from datetime import datetime, timedelta  # Добавляем timedelta

# =========================================================
#                       НАСТРОЙКИ
# =========================================================
TOKEN = "9197981692:AAGhSYEF1wfoTiLSolV-jvnKQtR0x1Vp_68"   
DB_PATH = "found_items.db"

bot = telebot.TeleBot(TOKEN)

CATEGORIES = ["Электроника", "Документы/пропуск", "Одежда",
              "Ключи", "Сумка/рюкзак", "Другое"]
BUILDINGS  = ["Корпус А", "Корпус Б", "Корпус В"]
WHERE_NOW  = ["У себя, готов передать"]

user_states = {}

# =========================================================
#                       БАЗА ДАННЫХ
# =========================================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS found_items (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            photo_file_id   TEXT,
            category        TEXT,
            building        TEXT,
            room            TEXT,
            where_is_now    TEXT,
            finder_tg_id    INTEGER,
            finder_username TEXT,
            contact         TEXT,
            found_at        TEXT,
            is_claimed      INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

init_db()

# =========================================================
#                         /START
# =========================================================
@bot.message_handler(commands=["start", "Start"])
def cmd_start(message):
    bot.send_message(
        message.chat.id,
        "Выберите:\n\n"
        "/Find — Нашёл вещь\n"
        "/Lost — Потерял вещь"
    )

# =========================================================
#                         /FIND
# =========================================================
@bot.message_handler(commands=["Find", "find"])
def find_start(message):
    chat_id = message.chat.id
    user_states[chat_id] = {"step": "photo"}
    bot.send_message(chat_id, "Отправь фото найденной вещи 📸")

@bot.message_handler(content_types=["photo"])
def step_photo(message):
    chat_id = message.chat.id
    state = user_states.get(chat_id)

    if not state or state.get("step") != "photo":
        bot.send_message(chat_id, "Чтобы добавить вещь — начни с команды /Find")
        return

    state["photo_file_id"] = message.photo[-1].file_id
    state["step"] = "category"

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(*[types.InlineKeyboardButton(cat, callback_data=f"cat:{cat}") for cat in CATEGORIES])
    bot.send_message(chat_id, "Выбери категорию вещи:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("cat:"))
def step_category(call):
    chat_id = call.message.chat.id
    state = user_states.get(chat_id)

    if not state or state.get("step") != "category":
        bot.answer_callback_query(call.id, "Начни заново с /Find")
        return

    state["category"] = call.data.split(":", 1)[1]
    state["step"] = "building"

    bot.answer_callback_query(call.id)
    # Защита от ошибки редактирования
    try:
        bot.edit_message_text(f"Категория: {state['category']}", chat_id, call.message.message_id)
    except Exception:
        pass

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(*[types.InlineKeyboardButton(b, callback_data=f"bld:{b}") for b in BUILDINGS])
    bot.send_message(chat_id, "Где нашёл? Выбери корпус:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("bld:"))
def step_building(call):
    chat_id = call.message.chat.id
    state = user_states.get(chat_id)

    if not state or state.get("step") != "building":
        bot.answer_callback_query(call.id, "Начни заново с /Find")
        return

    state["building"] = call.data.split(":", 1)[1]
    state["step"] = "room"

    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(f"Корпус: {state['building']}", chat_id, call.message.message_id)
    except Exception:
        pass

    bot.send_message(chat_id, "Напиши этаж и аудиторию (например: 3 этаж, 312):")

@bot.message_handler(func=lambda m: user_states.get(m.chat.id, {}).get("step") == "room")
def step_room(message):
    chat_id = message.chat.id
    state = user_states[chat_id]
    state["room"] = message.text
    state["step"] = "where"

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(*[types.InlineKeyboardButton(w, callback_data=f"whr:{w}") for w in WHERE_NOW])
    bot.send_message(chat_id, "Где вещь сейчас? Куда её отнёс?", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("whr:"))
def step_where(call):
    chat_id = call.message.chat.id
    state = user_states.get(chat_id)

    if not state or state.get("step") != "where":
        bot.answer_callback_query(call.id, "Начни заново с /Find")
        return

    state["where_is_now"] = call.data.split(":", 1)[1]
    state["step"] = "contact"

    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(f"Где сейчас: {state['where_is_now']}", chat_id, call.message.message_id)
    except Exception:
        pass

    bot.send_message(chat_id, "Напиши, как с тобой связаться (@username или телефон):")

@bot.message_handler(func=lambda m: user_states.get(m.chat.id, {}).get("step") == "contact")
def step_contact(message):
    chat_id = message.chat.id
    state = user_states[chat_id]
    state["contact"] = message.text

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO found_items
            (photo_file_id, category, building, room, where_is_now,
             finder_tg_id, finder_username, contact, found_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        state["photo_file_id"], state["category"], state["building"], state["room"],
        state["where_is_now"], message.from_user.id, message.from_user.username or "",
        state["contact"], datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))
    conn.commit()
    conn.close()

    bot.send_message(chat_id, "✅ Спасибо! Вещь сохранена в базу.\n\nЗапись будет видна в поиске 7 дней.")
    del user_states[chat_id]

# =========================================================
#                         /LOST
# =========================================================
@bot.message_handler(commands=["Lost", "lost"])
def lost_start(message):
    chat_id = message.chat.id
    user_states[chat_id] = {"step": "lost_category"}

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(*[types.InlineKeyboardButton(cat, callback_data=f"lcat:{cat}") for cat in CATEGORIES])
    bot.send_message(chat_id, "Что потерял? Выбери категорию:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("lcat:"))
def lost_category(call):
    chat_id = call.message.chat.id
    state = user_states.get(chat_id)

    if not state or state.get("step") != "lost_category":
        bot.answer_callback_query(call.id, "Начни заново с /Lost")
        return

    state["lost_category"] = call.data.split(":", 1)[1]
    state["step"] = "lost_building"

    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(f"Категория: {state['lost_category']}", chat_id, call.message.message_id)
    except Exception:
        pass

    markup = types.InlineKeyboardMarkup(row_width=2)
    buttons = [types.InlineKeyboardButton(b, callback_data=f"lbld:{b}") for b in BUILDINGS]
    buttons.append(types.InlineKeyboardButton("🤷‍♂️ Не помню", callback_data="lbld:Не помню"))
    markup.add(*buttons)
    
    bot.send_message(chat_id, "Где потерял? Выбери корпус (или 'Не помню'):", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("lbld:"))
def lost_building(call):
    chat_id = call.message.chat.id
    state = user_states.get(chat_id)

    if not state or state.get("step") != "lost_building":
        bot.answer_callback_query(call.id, "Начни заново с /Lost")
        return

    state["lost_building"] = call.data.split(":", 1)[1]
    building = state["lost_building"]

    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(f"Корпус: {building}", chat_id, call.message.message_id)
    except Exception:
        pass

    # Вычисляем точное время 7 дней назад через Python
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")

    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        if building == "Не помню":
            c.execute("""
                SELECT id, photo_file_id, category, building, room, where_is_now, found_at
                FROM found_items
                WHERE category = ? AND is_claimed = 0 AND found_at >= ?
                ORDER BY found_at DESC
            """, (state["lost_category"], week_ago))
        else:
            c.execute("""
                SELECT id, photo_file_id, category, building, room, where_is_now, found_at
                FROM found_items
                WHERE category = ? AND building = ? AND is_claimed = 0 AND found_at >= ?
                ORDER BY found_at DESC
            """, (state["lost_category"], building, week_ago))
            
        rows = c.fetchall()
        conn.close()

    except sqlite3.OperationalError as e:
        bot.send_message(chat_id, f"⚠️ Ошибка базы данных: {e}.\nПожалуйста, удалите файл found_items.db и перезапустите бота!")
        print(f"ОШИБКА БД: {e}")
        return

    if not rows:
        bot.send_message(chat_id, "😔 За последние 7 дней ничего похожего не находили (или вещь уже забрали).\n\nПопробуй другую категорию (/Lost).")
        del user_states[chat_id]
        return

    state["lost_items"] = rows
    state["lost_idx"] = 0
    state["step"] = "lost_browsing"
    show_lost_item(chat_id, 0)

def show_lost_item(chat_id, idx):
    state = user_states.get(chat_id)
    if not state or state.get("step") != "lost_browsing":
        return

    items = state["lost_items"]
    if idx < 0 or idx >= len(items):
        return

    item_id, file_id, cat, bld, room, where, found_at = items[idx]
    total = len(items)

    caption = (
        f"🔎 Находка {idx + 1}/{total}\n\n"
        f"Категория: {cat}\n"
        f"Найдено: {bld}, {room}\n"
        f"Где сейчас: {where}\n"
        f"Дата находки: {found_at}"
    )

    markup = types.InlineKeyboardMarkup(row_width=3)
    prev_btn = types.InlineKeyboardButton("◀", callback_data="lnav:prev" if idx > 0 else "lnav:noop")
    counter_btn = types.InlineKeyboardButton(f"{idx + 1}/{total}", callback_data="lnav:noop")
    next_btn = types.InlineKeyboardButton("▶", callback_data="lnav:next" if idx < total - 1 else "lnav:noop")
    claim_btn = types.InlineKeyboardButton("✅ Это моя вещь", callback_data=f"lclaim:{item_id}")
    
    markup.row(prev_btn, counter_btn, next_btn)
    markup.row(claim_btn)

    bot.send_photo(chat_id, file_id, caption=caption, reply_markup=markup)
    state["lost_idx"] = idx

@bot.callback_query_handler(func=lambda call: call.data.startswith("lnav:"))
def lost_nav(call):
    chat_id = call.message.chat.id
    action = call.data.split(":", 1)[1]

    if action == "noop":
        bot.answer_callback_query(call.id)
        return

    state = user_states.get(chat_id)
    if not state or state.get("step") != "lost_browsing":
        bot.answer_callback_query(call.id, "Начни заново с /Lost")
        return

    idx = state["lost_idx"] + (1 if action == "next" else -1)
    if 0 <= idx < len(state["lost_items"]):
        try:
            bot.delete_message(chat_id, call.message.message_id)
        except Exception:
            pass
        show_lost_item(chat_id, idx)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("lclaim:"))
def lost_claim(call):
    chat_id = call.message.chat.id
    item_id = int(call.data.split(":", 1)[1])

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute("SELECT finder_tg_id, finder_username, category, building, room, where_is_now, contact, is_claimed FROM found_items WHERE id = ?", (item_id,))
    row = c.fetchone()

    if not row:
        bot.answer_callback_query(call.id, "Запись не найдена")
        conn.close()
        return
        
    if row[7] == 1:
        bot.answer_callback_query(call.id, "Эту вещь уже забрали!", show_alert=True)
        conn.close()
        return

    finder_tg_id, finder_username, cat, bld, room, where, contact, _ = row
    claimant = call.from_user
    claimant_name = f"@{claimant.username}" if claimant.username else claimant.first_name

    c.execute("UPDATE found_items SET is_claimed = 1 WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()

    if finder_tg_id and finder_tg_id != claimant.id:
        try:
            bot.send_message(
                finder_tg_id,
                f"🔔 Пользователь {claimant_name} (id: {claimant.id}) утверждает, что найденная тобой вещь — его.\n\n"
                f"Категория: {cat}\nНайдено: {bld}, {room}\nГде сейчас: {where}\n\n"
                f"Если это правда — свяжись с ним: {claimant_name}"
            )
        except Exception:
            pass  

    bot.answer_callback_query(call.id, "Заявка отправлена нашедшему ✅")
    bot.send_message(
        chat_id,
        "✅ Заявка отправлена нашедшему.\n"
        "Эта вещь убрана из общего поиска.\n\n"
        f"Контакт нашедшего: {contact}\nГде вещь сейчас: {where}\nМесто находки: {bld}, {room}"
    )
    del user_states[chat_id]

# =========================================================
#                         FALLBACK
# =========================================================
@bot.message_handler(func=lambda m: True)
def fallback(message):
    bot.send_message(message.chat.id, "Не понимаю 🤔 Используй /Find или /Lost")

# =========================================================
#                         ЗАПУСК
# =========================================================
if __name__ == "__main__":
    print("Бот запущен...")
    try:
        bot.infinity_polling(skip_pending=True)
    except Exception as e:
        print(f"Ошибка polling: {e}")
