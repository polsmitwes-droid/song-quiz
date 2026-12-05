import os
import json
import urllib.request
import urllib.parse
import urllib.error

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
BOT_TOKEN = os.environ.get("BOT_TOKEN")
USERS_FILE = "users.json"

def get_musical_fact():
    prompt = "Напиши короткий, интересный и неожиданный факт о музыке или свежую музыкальную новость в разговорном стиле. Добавь в конце призыв зайти в музыкальный квиз t.me/traccerr_bot/Quiz и сыграть парочку раундов. Уложись в 3-4 предложения, без лишней воды."
    
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "User-Agent": "Mozilla/5.0"
    }
    payload = {
        "messages": [
            {"role": "system", "content": "Ты музыкальный редактор и меломан. Отвечай строго на русском языке."},
            {"role": "user", "content": prompt}
        ],
        "model": "qwen/qwen3.8-27b",
        "temperature": 0.7
    }
    
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req) as response:
            res_data = json.loads(response.read().decode())
            return res_data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        err_body = e.read().decode()
        print(f"Ошибка Groq API ({e.code}): {err_body}")
        return "В музыке снова происходит что-то странное, заходи проверить в квиз t.me/traccerr_bot/Quiz!"
    except Exception as e:
        print(f"Ошибка: {e}")
        return "В музыке снова происходит что-то странное, заходи проверить в квиз t.me/traccerr_bot/Quiz!"

def send_message(chat_id, text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text, "parse_mode": "HTML"}).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    try:
        with urllib.request.urlopen(req) as response:
            return json.loads(response.read().decode())
    except Exception as e:
        print(f"Ошибка отправки для {chat_id}: {e}")

def main():
    if not os.path.exists(USERS_FILE):
        print("Файл пользователей пуст")
        return
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        try:
            users = json.load(f)
        except:
            users = []
    if not users:
        print("Нет активных пользователей для рассылки")
        return
        
    text = get_musical_fact()
    print(text)
    
    for user_id in users:
        send_message(user_id, text)

if __name__ == "__main__":
    main()
