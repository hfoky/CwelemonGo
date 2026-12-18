import os
import json
import time
import uuid
import base64
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

app = Flask(__name__)
CORS(app)
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "cwelomongo_server_db.json")
IMAGES_DIR = os.path.join(BASE_DIR, "server_images")

if not os.path.exists(IMAGES_DIR):
    os.makedirs(IMAGES_DIR)

# Online status tracking: {username: last_active_timestamp}
ONLINE_USERS = {}
# Active battles: {battle_id: battle_dict}
ACTIVE_BATTLES = {}

def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data.get("users"), list):
                    users_list = data["users"]
                    users_dict = {}
                    for u in users_list:
                        if isinstance(u, dict) and "username" in u:
                            users_dict[u["username"]] = u
                        elif isinstance(u, str):
                            users_dict[u] = {"username": u, "password": "", "friends": []}
                    data["users"] = users_dict
                elif not isinstance(data.get("users"), dict):
                    data["users"] = {}
                if not isinstance(data.get("posts"), list):
                    data["posts"] = []
                if not isinstance(data.get("trades"), list):
                    data["trades"] = []
                return data
        except Exception as e:
            print(f"Error loading DB: {e}")
    return {"posts": [], "users": {}, "trades": []}

def save_db(data):
    try:
        temp_file = DB_FILE + ".tmp"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp_file, DB_FILE)
    except Exception as e:
        print(f"Error saving DB: {e}")

def get_base_url():
    host = request.host
    scheme = request.scheme
    return f"{scheme}://{host}"

def save_base64_image(base64_str):
    try:
        if "," in base64_str:
            base64_str = base64_str.split(",", 1)[1]
        img_bytes = base64.b64decode(base64_str)
        filename = f"{uuid.uuid4().hex}.jpg"
        filepath = os.path.join(IMAGES_DIR, filename)
        with open(filepath, "wb") as f:
            f.write(img_bytes)
        return f"/images/{filename}"
    except Exception as e:
        print(f"Error saving base64 image: {e}")
        return None

@app.route('/', methods=['GET'])
@app.route('/api/health', methods=['GET'])
def health():
    db = load_db()
    current_time = time.time()
    active_now = [user for user, last_seen in ONLINE_USERS.items() if current_time - last_seen < 45]
    return jsonify({
        "status": "online",
        "users_count": len(db.get("users", {})),
        "online_users_count": len(active_now),
        "online_users": active_now,
        "posts_count": len(db.get("posts", []))
    })

# --- USER AUTHENTICATION & FRIENDS ---
@app.route('/api/register', methods=['POST'])
def register():
    db = load_db()
    data = request.json or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()

    if not username or not password:
        return jsonify({"status": "error", "message": "Nick i hasło są wymagane"}), 400

    users = db.get("users", {})
    if username in users:
        return jsonify({"status": "error", "message": "Użytkownik o tym nicku już istnieje!"}), 400

    users[username] = {
        "username": username,
        "password": password,
        "friends": [],
        "created_at": time.time()
    }
    db["users"] = users
    save_db(db)
    ONLINE_USERS[username] = time.time()
    return jsonify({"status": "success", "message": "Konto zostało utworzone!", "username": username})

@app.route('/api/login', methods=['POST'])
def login():
    db = load_db()
    data = request.json or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()

    if not username or not password:
        return jsonify({"status": "error", "message": "Wpisz nick i hasło"}), 400

    users = db.get("users", {})
    user_record = users.get(username)

    if not user_record:
        users[username] = {
            "username": username,
            "password": password,
            "friends": [],
            "created_at": time.time()
        }
        db["users"] = users
        save_db(db)
        ONLINE_USERS[username] = time.time()
        return jsonify({"status": "success", "message": "Utworzono nowe konto i zalogowano!", "username": username})

    if user_record.get("password") != password:
        return jsonify({"status": "error", "message": "Niepoprawne hasło dla tego użytkownika!"}), 401

    ONLINE_USERS[username] = time.time()
    return jsonify({"status": "success", "message": "Zalogowano pomyślnie!", "username": username})

@app.route('/api/friends/add', methods=['POST'])
def add_friend():
    db = load_db()
    data = request.json or {}
    username = data.get("username")
    friend = data.get("friend")

    if not username or not friend:
        return jsonify({"status": "error", "message": "Brak nazwy użytkownika"}), 400

    users = db.get("users", {})
    user_rec = users.get(username)
    if not user_rec:
        user_rec = {"username": username, "password": "", "friends": []}
        users[username] = user_rec

    friends_list = user_rec.get("friends", [])
    if friend not in friends_list and friend != username:
        friends_list.append(friend)
        user_rec["friends"] = friends_list
        db["users"] = users
        save_db(db)

    return jsonify({"status": "success", "message": f"Dodano @{friend} do znajomych!", "friends": friends_list})

@app.route('/api/friends/list', methods=['GET'])
def get_friends():
    db = load_db()
    username = request.args.get('username')
    users = db.get("users", {})
    user_rec = users.get(username, {})
    return jsonify(user_rec.get("friends", []))

# --- ONLINE PRESENCE ---
@app.route('/api/heartbeat', methods=['POST'])
def heartbeat():
    data = request.json or {}
    username = (data.get("username") or "").strip()
    if username:
        ONLINE_USERS[username] = time.time()
    current_time = time.time()
    active_users = [u for u, last_seen in ONLINE_USERS.items() if current_time - last_seen < 45]
    return jsonify({"status": "ok", "online_count": len(active_users), "online_users": active_users})

@app.route('/api/online_users', methods=['GET'])
def get_online_users():
    current_time = time.time()
    active_users = [user for user, last_seen in ONLINE_USERS.items() if current_time - last_seen < 45]
    return jsonify(active_users)

# --- IMAGE UPLOAD & SERVING ---
@app.route('/images/<filename>', methods=['GET'])
def serve_image(filename):
    return send_from_directory(IMAGES_DIR, filename)

@app.route('/api/upload', methods=['POST'])
def upload_file():
    base_url = get_base_url()
    if 'file' in request.files:
        file = request.files['file']
        if file.filename != '':
            ext = os.path.splitext(file.filename)[1] or ".jpg"
            filename = f"{uuid.uuid4().hex}{ext}"
            filepath = os.path.join(IMAGES_DIR, filename)
            file.save(filepath)
            return jsonify({"status": "success", "url": f"{base_url}/images/{filename}"})

    data = request.json or {}
    if "image_data" in data:
        url = save_base64_image(data["image_data"])
        if url:
            return jsonify({"status": "success", "url": f"{base_url}{url}"})

    return jsonify({"error": "Brak pliku"}), 400

# --- POSTS / FEED ---
@app.route('/api/posts', methods=['GET'])
def get_posts():
    db = load_db()
    posts = db.get("posts", [])
    base_url = get_base_url()

    formatted_posts = []
    for post in posts:
        p = dict(post)
        img = p.get("imagePath", "")
        if img.startswith("/images/"):
            p["imagePath"] = f"{base_url}{img}"
        elif img.startswith("http://") or img.startswith("https://"):
            pass
        elif img.startswith("/"):
            p["imagePath"] = f"{base_url}{img}"
        elif img.startswith("file://") or img.startswith("content://"):
            pass
        formatted_posts.append(p)

    return jsonify(formatted_posts)

@app.route('/api/posts', methods=['POST'])
def add_post():
    db = load_db()
    data = request.json
    if data:
        posts = db.get("posts", [])
        author = data.get("author", "Trener")

        img_path = data.get("imagePath", "")
        if img_path.startswith("data:image"):
            saved_url = save_base64_image(img_path)
            if saved_url:
                base_url = get_base_url()
                data["imagePath"] = f"{base_url}{saved_url}"

        posts.insert(0, data)

        users = db.get("users", {})
        if author not in users:
            users[author] = {"username": author, "password": "", "friends": [], "created_at": time.time()}
            db["users"] = users

        db["posts"] = posts
        save_db(db)
        return jsonify({"status": "success", "total": len(posts)})
    return jsonify({"error": "No JSON data provided"}), 400

@app.route('/api/posts/delete', methods=['POST'])
def delete_post():
    db = load_db()
    data = request.json or {}
    post_id = data.get("id")
    timestamp = data.get("timestamp")
    image_path = data.get("imagePath")

    posts = db.get("posts", [])
    new_posts = []
    for p in posts:
        match = False
        if post_id is not None and p.get("id") == post_id:
            match = True
        elif timestamp is not None and p.get("timestamp") == timestamp:
            match = True
        elif image_path and image_path in p.get("imagePath", ""):
            match = True

        if not match:
            new_posts.append(p)

    db["posts"] = new_posts
    save_db(db)
    return jsonify({"status": "success", "remaining": len(new_posts)})

# --- TRADES ---
@app.route('/api/trade/create', methods=['POST'])
def create_trade():
    db = load_db()
    data = request.json or {}
    sender = data.get("sender")
    target = data.get("target")
    title = data.get("title", "Cwelomon")
    image_url = data.get("image_url", "")
    bottles_price = int(data.get("bottles_price", 50))

    if not sender:
        return jsonify({"status": "error", "message": "Brak nadawcy"}), 400

    trade_id = f"trade_{uuid.uuid4().hex[:8]}"
    new_trade = {
        "id": trade_id,
        "sender": sender,
        "target": target,
        "title": title,
        "image_url": image_url,
        "bottles_price": bottles_price,
        "status": "pending",
        "created_at": time.time()
    }
    trades = db.get("trades", [])
    trades.insert(0, new_trade)
    db["trades"] = trades
    save_db(db)
    return jsonify({"status": "success", "message": "Wysłano ofertę wymiany!", "trade": new_trade})

@app.route('/api/trade/list', methods=['GET'])
def get_trades():
    db = load_db()
    trades = db.get("trades", [])
    user = request.args.get('user')
    if user:
        filtered = [t for t in trades if t.get('target') == user or t.get('sender') == user or t.get('target') == 'public']
        return jsonify(filtered)
    return jsonify(trades)

@app.route('/api/trade/accept', methods=['POST'])
def accept_trade():
    db = load_db()
    data = request.json or {}
    trade_id = data.get("trade_id")
    user = request.args.get('user') or data.get("user")

    trades = db.get("trades", [])
    for t in trades:
        if t.get("id") == trade_id:
            t["status"] = "accepted"
            t["buyer"] = user
            save_db(db)
            return jsonify({"status": "success", "message": f"Wymiana zaakceptowana przez @{user}!"})

    return jsonify({"status": "error", "message": "Nie znaleziono oferty"}), 404

# --- ONLINE PVP ARENA BATTLES ---
@app.route('/api/arena/battles', methods=['GET'])
def get_arena_battles():
    return jsonify(list(ACTIVE_BATTLES.values()))

@app.route('/api/arena/join', methods=['POST'])
def join_arena():
    data = request.json or {}
    username = data.get("username", "Trener")
    pokemon_name = data.get("pokemon_name", "Cwelomon")
    hp = int(data.get("hp", 100))
    attack = int(data.get("attack", 25))
    image_url = data.get("image_url", "")
    target_friend = data.get("target_friend")

    if target_friend:
        battle_id = f"battle_{uuid.uuid4().hex[:8]}"
        new_battle = {
            "id": battle_id,
            "status": "waiting",
            "p1_name": username,
            "p1_pokemon": pokemon_name,
            "p1_image": image_url,
            "p1_hp": hp,
            "p1_max_hp": hp,
            "p1_attack": attack,
            "p2_name": target_friend,
            "p2_pokemon": None,
            "p2_image": None,
            "p2_hp": 0,
            "p2_max_hp": 0,
            "p2_attack": 0,
            "turn": username,
            "log": [f"⚔️ Trener @{username} wyzwał znajomego @{target_friend} na bitwę z {pokemon_name}! Czekanie na @{target_friend}..."]
        }
        ACTIVE_BATTLES[battle_id] = new_battle
        return jsonify({"status": "created", "battle": new_battle})

    for b_id, battle in ACTIVE_BATTLES.items():
        if battle.get("status") == "waiting":
            if battle.get("p2_name") == username or (battle.get("p2_name") is None and battle.get("p1_name") != username):
                battle["p2_name"] = username
                battle["p2_pokemon"] = pokemon_name
                battle["p2_image"] = image_url
                battle["p2_hp"] = hp
                battle["p2_max_hp"] = hp
                battle["p2_attack"] = attack
                battle["status"] = "in_progress"
                battle["turn"] = battle["p1_name"]
                battle["log"].append(f"⚔️ Trener @{username} dołączył do bitwy z {pokemon_name}!")
                return jsonify({"status": "success", "battle": battle})

    battle_id = f"battle_{uuid.uuid4().hex[:8]}"
    new_battle = {
        "id": battle_id,
        "status": "waiting",
        "p1_name": username,
        "p1_pokemon": pokemon_name,
        "p1_image": image_url,
        "p1_hp": hp,
        "p1_max_hp": hp,
        "p1_attack": attack,
        "p2_name": None,
        "p2_pokemon": None,
        "p2_image": None,
        "p2_hp": 0,
        "p2_max_hp": 0,
        "p2_attack": 0,
        "turn": username,
        "log": [f"Trener @{username} stworzył pokój bitewny dla {pokemon_name}! Czekanie na przeciwnika..."]
    }
    ACTIVE_BATTLES[battle_id] = new_battle
    return jsonify({"status": "created", "battle": new_battle})

@app.route('/api/arena/join_battle', methods=['POST'])
def join_battle():
    data = request.json or {}
    battle_id = data.get("battle_id")
    username = data.get("username", "Trener")
    pokemon_name = data.get("pokemon_name", "Cwelomon")
    hp = int(data.get("hp", 100))
    attack = int(data.get("attack", 25))
    image_url = data.get("image_url", "")

    battle = ACTIVE_BATTLES.get(battle_id)
    if not battle:
        return jsonify({"status": "error", "message": "Bitwa nie istnieje"}), 404

    battle["p2_name"] = username
    battle["p2_pokemon"] = pokemon_name
    battle["p2_image"] = image_url
    battle["p2_hp"] = hp
    battle["p2_max_hp"] = hp
    battle["p2_attack"] = attack
    battle["status"] = "in_progress"
    battle["turn"] = battle["p1_name"]
    battle["log"].append(f"⚔️ Trener @{username} dołączył do bitwy znajomego!")
    return jsonify({"status": "success", "battle": battle})

@app.route('/api/arena/cancel', methods=['POST'])
def cancel_battle():
    data = request.json or {}
    battle_id = data.get("battle_id")
    if battle_id in ACTIVE_BATTLES:
        del ACTIVE_BATTLES[battle_id]
        return jsonify({"status": "success", "message": "Anulowano bitwę"})
    return jsonify({"error": "Nie znaleziono bitwy"}), 404

@app.route('/api/arena/action', methods=['POST'])
def arena_action():
    data = request.json or {}
    battle_id = data.get("battle_id")
    player = data.get("player")
    action_type = data.get("action")

    battle = ACTIVE_BATTLES.get(battle_id)
    if not battle:
        return jsonify({"error": "Bitwa nie istnieje"}), 404

    if battle["status"] != "in_progress":
        return jsonify({"error": "Bitwa nie jest aktywna", "battle": battle})

    is_p1 = (player == battle["p1_name"])
    attacker_poke = battle["p1_pokemon"] if is_p1 else battle["p2_pokemon"]
    defender_poke = battle["p2_pokemon"] if is_p1 else battle["p1_pokemon"]
    defender_name = battle["p2_name"] if is_p1 else battle["p1_name"]
    base_atk = battle["p1_attack"] if is_p1 else battle["p2_attack"]

    if action_type == "attack":
        damage = base_atk
        if is_p1:
            battle["p2_hp"] = max(0, battle["p2_hp"] - damage)
        else:
            battle["p1_hp"] = max(0, battle["p1_hp"] - damage)
        battle["log"].append(f"{player} ({attacker_poke}) zadaje {damage} obrażeń {defender_name} ({defender_poke})!")

    elif action_type == "special":
        damage = int(base_atk * 1.5)
        if is_p1:
            battle["p2_hp"] = max(0, battle["p2_hp"] - damage)
        else:
            battle["p1_hp"] = max(0, battle["p1_hp"] - damage)
        battle["log"].append(f"💥 {player} ({attacker_poke}) odpala SUPER ATAK za {damage} obrażeń!")

    elif action_type == "heal":
        heal_amt = 30
        if is_p1:
            battle["p1_hp"] = min(battle["p1_max_hp"], battle["p1_hp"] + heal_amt)
        else:
            battle["p2_hp"] = min(battle["p2_max_hp"], battle["p2_hp"] + heal_amt)
        battle["log"].append(f"🧪 {player} leczy swojego {attacker_poke} o +{heal_amt} HP!")

    # Check for winner
    if battle["p1_hp"] <= 0:
        battle["status"] = "finished"
        battle["winner"] = battle["p2_name"]
        battle["log"].append(f"🏆 Trener {battle['p2_name']} wygrywa bitwę!")
    elif battle["p2_hp"] <= 0:
        battle["status"] = "finished"
        battle["winner"] = battle["p1_name"]
        battle["log"].append(f"🏆 Trener {battle['p1_name']} wygrywa bitwę!")
    else:
        battle["turn"] = defender_name

    return jsonify({"status": "success", "battle": battle})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)
