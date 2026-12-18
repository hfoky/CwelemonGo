import os
import json
from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

DB_FILE = "cwelomongo_server_db.json"
IMAGES_DIR = "server_images"

if not os.path.exists(IMAGES_DIR):
    os.makedirs(IMAGES_DIR)

def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {"posts": [], "users": []}

def save_db(data):
    try:
        with open(DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving DB: {e}")

@app.route('/', methods=['GET'])
@app.route('/api/health', methods=['GET'])
def health():
    db = load_db()
    return jsonify({
        "status": "online",
        "users_count": len(db.get("users", [])),
        "posts_count": len(db.get("posts", []))
    })

@app.route('/api/posts', methods=['GET'])
def get_posts():
    db = load_db()
    return jsonify(db.get("posts", []))

@app.route('/api/posts', methods=['POST'])
def add_post():
    db = load_db()
    data = request.json
    if data:
        posts = db.get("posts", [])
        users = set(db.get("users", []))
        posts.insert(0, data)
        if 'author' in data:
            users.add(data['author'])
        db["posts"] = posts
        db["users"] = list(users)
        save_db(db)
        return jsonify({"status": "success", "total": len(posts)})
    return jsonify({"error": "No JSON data provided"}), 400

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)
