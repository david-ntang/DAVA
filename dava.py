from flask import Flask, render_template, request, jsonify, session, redirect
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)

app.secret_key = "dava_secret_key_for_session"

DATABASE = "dava.db"


# =====================================
# DATABASE
# =====================================

def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def create_database():

    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


# =====================================
# IN-MEMORY CHAT STORE
# =====================================

chats_db = {}


def get_current_chats():

    user_id = session.get("user_id")

    if user_id not in chats_db:
        chats_db[user_id] = []

    return chats_db[user_id]


# =====================================
# HOME
# =====================================

@app.route("/")
def index():

    if "user_id" not in session:
        return redirect("/login")

    return render_template("index.html")


# =====================================
# REGISTER PAGE
# =====================================

@app.route("/register")
def register_page():

    if "user_id" in session:
        return redirect("/")

    return render_template("register.html")


# =====================================
# REGISTER USER
# =====================================

@app.route("/register", methods=["POST"])
def register():

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name or not email or not password:

        return render_template(
            "register.html",
            error="Please fill in all fields."
        )

    if len(password) < 6:

        return render_template(
            "register.html",
            error="Password must be at least 6 characters."
        )

    password_hash = generate_password_hash(password)

    connection = get_db()

    try:

        connection.execute("""
            INSERT INTO users (name, email, password)
            VALUES (?, ?, ?)
        """, (
            name,
            email,
            password_hash
        ))

        connection.commit()

    except sqlite3.IntegrityError:

        connection.close()

        return render_template(
            "register.html",
            error="An account with this email already exists."
        )

    connection.close()

    return redirect("/login")


# =====================================
# LOGIN PAGE
# =====================================

@app.route("/login")
def login_page():

    if "user_id" in session:
        return redirect("/")

    return render_template("login.html")


# =====================================
# LOGIN USER
# =====================================

@app.route("/login", methods=["POST"])
def login():

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:

        return render_template(
            "login.html",
            error="Please enter your email and password."
        )

    connection = get_db()

    user = connection.execute("""
        SELECT * FROM users
        WHERE email = ?
    """, (email,)).fetchone()

    connection.close()

    if user is None:

        return render_template(
            "login.html",
            error="Invalid email or password."
        )

    if not check_password_hash(
        user["password"],
        password
    ):

        return render_template(
            "login.html",
            error="Invalid email or password."
        )

    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    session["user_email"] = user["email"]

    return redirect("/")


# =====================================
# LOGOUT
# =====================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# =====================================
# GET CURRENT USER
# =====================================

@app.route("/api/user")
def current_user():

    if "user_id" not in session:

        return jsonify({
            "logged_in": False
        })

    return jsonify({
        "logged_in": True,
        "id": session["user_id"],
        "name": session["user_name"],
        "email": session["user_email"]
    })


# =====================================
# GET CHATS
# =====================================

@app.route("/api/chats", methods=["GET"])
def get_chats():

    if "user_id" not in session:

        return jsonify({
            "error": "Not logged in"
        }), 401

    chats = get_current_chats()

    summary = [
        {
            "id": chat["id"],
            "title": chat["title"]
        }

        for chat in chats
    ]

    # IMPORTANT:
    # JavaScript expects { "chats": [...] }

    return jsonify({
        "chats": summary
    })


# =====================================
# NEW CHAT
# =====================================

@app.route("/api/chats/new", methods=["POST"])
def new_chat():

    if "user_id" not in session:

        return jsonify({
            "error": "Not logged in"
        }), 401

    chats = get_current_chats()

    # Use a safe new ID
    if chats:
        new_id = max(
            chat["id"]
            for chat in chats
        ) + 1
    else:
        new_id = 1

    new_item = {

        "id": new_id,

        "title": f"New Chat {new_id}",

        "messages": []

    }

    chats.append(new_item)

    return jsonify(new_item)


# =====================================
# GET CHAT HISTORY
# =====================================

@app.route("/api/chats/<int:chat_id>", methods=["GET"])
def get_chat_history(chat_id):

    if "user_id" not in session:

        return jsonify({
            "error": "Not logged in"
        }), 401

    chats = get_current_chats()

    chat = next(
        (
            chat for chat in chats
            if chat["id"] == chat_id
        ),
        None
    )

    if chat:

        return jsonify(chat)

    return jsonify({
        "error": "Chat not found"
    }), 404


# =====================================
# DELETE CHAT
# =====================================

@app.route(
    "/api/chats/<int:chat_id>",
    methods=["DELETE"]
)
def delete_chat(chat_id):

    if "user_id" not in session:

        return jsonify({
            "error": "Not logged in"
        }), 401

    chats = get_current_chats()

    original_length = len(chats)

    chats_db[session["user_id"]] = [
        chat
        for chat in chats
        if chat["id"] != chat_id
    ]

    if len(chats_db[session["user_id"]]) == original_length:

        return jsonify({
            "error": "Chat not found"
        }), 404

    return jsonify({
        "success": True
    })


# =====================================
# CHAT WITH DAVA
# =====================================

@app.route("/api/chat", methods=["POST"])
def handle_message():

    if "user_id" not in session:

        return jsonify({
            "error": "Not logged in"
        }), 401

    data = request.get_json() or {}

    user_message = data.get(
        "message",
        ""
    ).strip()

    chat_id = data.get("chat_id")

    if not user_message:

        return jsonify({
            "error": "Empty message"
        }), 400

    chats = get_current_chats()

    # Convert chat_id to integer if possible
    try:
        if chat_id is not None:
            chat_id = int(chat_id)
    except (TypeError, ValueError):
        chat_id = None

    chat = next(
        (
            chat for chat in chats
            if chat["id"] == chat_id
        ),
        None
    )

    # =====================================
    # CREATE CHAT IF NEEDED
    # =====================================

    if not chat:

        if chats:
            new_id = max(
                chat["id"]
                for chat in chats
            ) + 1
        else:
            new_id = 1

        chat = {

            "id": new_id,

            "title": (
                user_message[:20]
                + (
                    "..."
                    if len(user_message) > 20
                    else ""
                )
            ),

            "messages": []

        }

        chats.append(chat)


    # =====================================
    # SAVE USER MESSAGE
    # =====================================

    chat["messages"].append({

        "role": "user",

        "content": user_message

    })


    # =====================================
    # DAVA RESPONSE
    # =====================================

    bot_reply = (
        f"Hello from DAVA! "
        f"You said: **{user_message}**"
    )


    # =====================================
    # SAVE DAVA MESSAGE
    # =====================================

    chat["messages"].append({

        "role": "assistant",

        "content": bot_reply

    })


    # =====================================
    # UPDATE CHAT TITLE
    # =====================================

    if len(chat["messages"]) <= 2:

        chat["title"] = (
            user_message[:20]
            + (
                "..."
                if len(user_message) > 20
                else ""
            )
        )


    # =====================================
    # RETURN RESPONSE
    # =====================================

    return jsonify({

        "chat_id": chat["id"],

        "title": chat["title"],

        "response": bot_reply

    })


# =====================================
# START DAVA
# =====================================

if __name__ == "__main__":

    create_database()

    print("")
    print("===================================")
    print(" DAVA - David's Virtual Assistant")
    print("===================================")
    print("")
    print("Database ready.")
    print("Starting DAVA...")
    print("")

    app.run(
        debug=True,
        port=5000
    )