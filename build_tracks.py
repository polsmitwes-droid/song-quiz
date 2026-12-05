import json
import re
import time
import urllib.parse
import urllib.request

ARTISTS = {
    "ru_rock": [
        "Кино", "Король и Шут", "ДДТ", "Би-2", "Сплин", "Ария",
        "Наутилус Помпилиус", "Агата Кристи", "Сектор Газа", "Земфира",
        "Мумий Тролль", "Звери", "Кипелов", "Чайф", "Танцы Минус",
        "Смысловые Галлюцинации", "Пикник", "Ляпис Трубецкой", "Ночные Снайперы",
        "Три дня дождя"
    ],
    "ru_pop": [
        "Руки Вверх", "Zivert", "Баста", "МакSим", "Валерий Меладзе",
        "Дима Билан", "Сергей Лазарев", "Полина Гагарина", "ANNA ASTI",
        "Miyagi", "Скриптонит", "Егор Крид", "Люся Чеботина", "Dabro",
        "Ёлка", "Дискотека Авария", "Иванушки International", "Монеточка",
        "INSTASAMKA", "HammAli & Navai", "Мот", "JONY", "NILETTO"
    ],
    "ru_chanson": [
        "Михаил Круг", "Григорий Лепс", "Михаил Шуфутинский", "Любэ",
        "Стас Михайлов", "Александр Розенбаум", "Сергей Трофимов",
        "Бутырка", "Ирина Круг", "Елена Ваенга"
    ],
    "foreign": [
        "Queen", "Rammstein", "Nirvana", "Linkin Park", "Metallica",
        "Eminem", "Michael Jackson", "Rihanna", "Lady Gaga", "The Weeknd",
        "Billie Eilish", "Imagine Dragons", "AC/DC", "Lana Del Rey", "ABBA"
    ]
}

LIMIT_PER_ARTIST = {
    "ru_rock": 7,
    "ru_pop": 6,
    "ru_chanson": 6,
    "foreign": 6
}

BAD_WORDS = re.compile(
    r"(remix|live|karaoke|instrumental|acoustic|demo|edit|mix|version|cover|remaster|feat\.|sped up|slowed|минус|караоке|ремикс|концерт)",
    re.IGNORECASE
)

def fetch_artist_tracks(artist: str, genre: str, limit: int):
    q = urllib.parse.quote(artist)
    url = f"https://itunes.apple.com/search?term={q}&country=ru&entity=song&limit=25"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"Skip {artist}: {e}")
        return []

    found = []
    seen_titles = set()
    for item in data.get("results", []):
        title = item.get("trackName", "").strip()
        art = item.get("artistName", "").strip()
        if not title or not art:
            continue
        if BAD_WORDS.search(title):
            continue
        clean_title = re.sub(r"\s*\([^)]*\)", "", title).strip()
        if len(clean_title) < 2 or len(clean_title) > 45:
            continue
        key = clean_title.lower()
        if key in seen_titles:
            continue
        if artist.lower() not in art.lower():
            continue
        seen_titles.add(key)
        found.append({
            "artist": artist,
            "title": clean_title,
            "genre": genre
        })
        if len(found) >= limit:
            break
    return found

all_tracks = []
for genre, names in ARTISTS.items():
    for name in names:
        tracks = fetch_artist_tracks(name, genre, LIMIT_PER_ARTIST[genre])
        all_tracks.extend(tracks)
        print(f"[{genre}] {name}: +{len(tracks)}")
        time.sleep(0.25)

with open("tracks.json", "w", encoding="utf-8") as f:
    json.dump(all_tracks, f, ensure_ascii=False, indent=2)

print(f"\nГотово! Всего треков в tracks.json: {len(all_tracks)}")
