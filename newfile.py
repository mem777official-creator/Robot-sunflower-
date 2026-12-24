import telebot
import random
import json
import os
import time

TOKEN = '9130279851:AAGjcru0k9W4eq7X0zeo7Pd8eaRlIijBFRU'
ADMIN_ID = 8392665953

bot = telebot.TeleBot(TOKEN)
DB_FILE = 'chat_memory.json'
USERS_FILE = 'chat_users.json'
JOKES_FILE = 'chat_jokes.json'

recent_replies = []  # Запоминаем последние 15 ответов, чтобы не повторяться
msg_counter = 0      # Счётчик сообщений в чате

# Точные ответы на конкретные фразы в чате
CUSTOM_REPLIES = {
    "всем бан": "МАССОВЫЙ БАН!",
    "пчелка": "Бзззззз",
    "пчёлка": "Бзззззз",
    "Никита": "он поганец я проверял",
    "мем": "а он мой создатель кста, значит он мне отец, где алименты?"
}

# Слова-обращения, на которые бот отвечает случайным бредом или шуткой
TRIGGERS = ["говорун", "друн", "бот"]

DEFAULT_JOKES = [
    "Жди докс {user} (шутка)",
    "Пошёл вон {user}",
    "Я сегодня на чилле",
    "Мем смешной, ситуация страшная",
    "Я ворую печеньки из чата",
    "Я вериті",
    "Кто опять разбудил {user}?",
    "Система дала сбой, виноват {user}"
]

def load_data(filename, default):
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    return default

def save_data(filename, data):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)

memory = load_data(DB_FILE, {})
users = load_data(USERS_FILE, [])
jokes = load_data(JOKES_FILE, DEFAULT_JOKES)

def learn(text):
    words = text.split()
    if len(words) < 2:
        return
    for i in range(len(words) - 1):
        w1, w2 = words[i].lower(), words[i+1]
        if w1 not in memory:
            memory[w1] = []
        memory[w1].append(w2)
    save_data(DB_FILE, memory)

def build_markov():
    if not memory:
        return None
    word = random.choice(list(memory.keys()))
    phrase = [word.capitalize()]
    for _ in range(random.randint(4, 15)):
        next_words = memory.get(word.lower())
        if not next_words:
            break
        word = random.choice(next_words)
        phrase.append(word)
    return ' '.join(phrase)

def get_joke():
    if not jokes:
        return None
    template = random.choice(jokes)
    random_user = random.choice(users) if users else "кто-то"
    return template.replace("{user}", random_user)

def generate_phrase(only_joke=False):
    global recent_replies
    res = None
    # Делаем до 15 попыток подобрать фразу, которой не было в последних 15 ответах
    for _ in range(15):
        if only_joke:
            candidate = get_joke()
        else:
            if jokes and (not memory or random.random() < 0.2):
                candidate = get_joke()
            else:
                candidate = build_markov()
                
        if candidate and candidate not in recent_replies:
            res = candidate
            break
            
    if not res:
        res = candidate
        
    if res:
        recent_replies.append(res)
        if len(recent_replies) > 15:
            recent_replies.pop(0)
            
    return res

@bot.message_handler(content_types=['text'])
def handle_message(message):
    global msg_counter
    if message.from_user and not message.from_user.is_bot:
        tag = f"@{message.from_user.username}" if message.from_user.username else message.from_user.first_name
        if tag and tag not in users:
            users.append(tag)
            save_data(USERS_FILE, users)

    text = message.text.strip()

    # Добавление шутки (только для вас по ADMIN_ID)
    if text.startswith('/addjoke'):
        if message.from_user.id != ADMIN_ID:
            bot.reply_to(message, "Эта команда доступна только создателю бота!")
            return
        
        parts = text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, "Напишите текст шутки после команды, например:\n/addjoke Привет {user}")
            return
        
        new_joke = parts[1].strip()
        jokes.append(new_joke)
        save_data(JOKES_FILE, jokes)
        bot.reply_to(message, f"Готово! Добавил фразу в базу (всего шуток: {len(jokes)}).")
        return

    # Выдача шутки по команде
    if text.startswith('/joke'):
        reply = generate_phrase(only_joke=True)
        if reply:
            bot.send_message(message.chat.id, reply)
        return

    if text.startswith('/'):
        return

    # Запоминаем сообщение для обучения и увеличиваем счётчик
    learn(text)
    msg_counter += 1
    lower_text = text.lower()

    # Проверяем точные триггер-фразы из CUSTOM_REPLIES
    for trigger, custom_answer in CUSTOM_REPLIES.items():
        if trigger == "Никита":
            if "Никита" in text:
                bot.reply_to(message, custom_answer)
                return
        elif trigger in lower_text:
            bot.reply_to(message, custom_answer)
            return

    # Отвечаем на реплай, на триггер-слово или строго на каждое 5-е сообщение
    has_trigger = any(word in lower_text for word in TRIGGERS)
    is_reply = message.reply_to_message and message.reply_to_message.from_user.id == bot.get_me().id

    if is_reply or has_trigger or (msg_counter % 5 == 0):
        reply = generate_phrase(only_joke=False)
        if reply:
            bot.reply_to(message, reply)

print("Бот запущен!")
while True:
    try:
        bot.infinity_polling(timeout=20, long_polling_timeout=10, skip_pending=True)
    except Exception as e:
        print(f"Переподключение: {e}")
        time.sleep(3)




