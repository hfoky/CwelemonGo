from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

posts = []
users = set()

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({"status": "online", "users_count": len(users), "posts_count": len(posts)})

@app.route('/api/posts', methods=['GET'])
def get_posts():
    return jsonify(posts)

@app.route('/api/posts', methods=['POST'])
def add_post():
    data = request.json
    if data:
        posts.insert(0, data)
        if 'author' in data:
            users.add(data['author'])
    return jsonify({"status": "success", "total": len(posts)})

@app.route('/api/stats', methods=['GET'])
def get_stats():
    return jsonify({"registered_users": len(users) if users else 1, "total_catches": len(posts)})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
