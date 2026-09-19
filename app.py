from flask import Flask, render_template, request, jsonify, session, redirect
from ollama import chat
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import json
import os
import uuid


app = Flask(__name__)

app.secret_key = "dava_secret_key_for_session"

MODEL = "qwen2.5-coder:1.5b"

DATABASE = "dava.db"
CHAT_HISTORY_FILE = "chat_history.json"
MEMORY_FILE = "memory.txt"



# =========================
# DATABASE
# =========================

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


# Create database when the app starts
create_database()

# =========================
# USER AUTHENTICATION
# =========================

@app.route("/register")
def register_page():

    if "user_id" in session:
        return redirect("/")

    return render_template("register.html")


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


# =========================
# LOGIN
# =========================

@app.route("/login")
def login_page():

    if "user_id" in session:
        return redirect("/")

    return render_template("login.html")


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


# =========================
# LOGOUT
# =========================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# =========================
# CURRENT USER
# =========================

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


# =========================
# LOGIN PROTECTION
# =========================

@app.before_request
def protect_pages():

    public_routes = [
        "login_page",
        "login",
        "register_page",
        "register",
        "static"
    ]

    if request.endpoint in public_routes:
        return

    if "user_id" not in session:

        if request.path.startswith("/api/") or request.path in [
            "/chat",
            "/new-chat",
            "/chats",
            "/chat-history",
            "/clear-chat",
            "/delete-chat"
        ]:

            return jsonify({
                "error": "Not logged in"
            }), 401

        return redirect("/login")


# =========================
# FILE HELPERS
# =========================

def load_all_chats():

    if not os.path.exists(CHAT_HISTORY_FILE):
        return {}

    try:

        with open(
            CHAT_HISTORY_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

            # Convert old format to new format
            if isinstance(data, list):
                return {
                    "legacy": data
                }

            return data

    except:

        return {}


def save_all_chats(chats):

    with open(
        CHAT_HISTORY_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            chats,
            file,
            indent=2,
            ensure_ascii=False
        )


def get_user_chats():

    all_chats = load_all_chats()

    user_id = str(session["user_id"])

    if user_id not in all_chats:
        all_chats[user_id] = []

    return all_chats[user_id]


def save_user_chats(user_chats):

    all_chats = load_all_chats()

    user_id = str(session["user_id"])

    all_chats[user_id] = user_chats

    save_all_chats(all_chats)


# =========================
# MEMORY
# =========================

def load_memory():

    if not os.path.exists(MEMORY_FILE):
        return ""

    try:

        with open(
            MEMORY_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            return file.read()

    except:

        return ""


def save_memory(memory):

    with open(
        MEMORY_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(memory)


# =========================
# CHAT HELPERS
# =========================

def create_chat():

    chats = get_user_chats()

    chat_data = {

        "id": str(uuid.uuid4()),

        "title": "New Chat",

        "messages": []

    }

    chats.insert(0, chat_data)

    save_user_chats(chats)

    return chat_data


def get_chat(chat_id):

    chats = get_user_chats()

    for chat_data in chats:

        if str(chat_data["id"]) == str(chat_id):

            return chat_data

    return None


def update_chat(chat_data):

    chats = get_user_chats()

    for index, item in enumerate(chats):

        if str(item["id"]) == str(chat_data["id"]):

            chats[index] = chat_data

            break

    save_user_chats(chats)


# =========================
# HOME
# =========================

@app.route("/")
def home():

    return render_template("index.html")


# =========================
# NEW CHAT
# =========================

@app.route("/new-chat", methods=["POST"])
def new_chat():

    chat_data = create_chat()

    return jsonify({

        "success": True,

        "id": chat_data["id"],

        "title": chat_data["title"]

    })


# =========================
# GET ALL CHATS
# =========================

@app.route("/chats", methods=["GET"])
def chats():

    all_chats = get_user_chats()

    result = []

    for chat_data in all_chats:

        result.append({

            "id": chat_data["id"],

            "title": chat_data.get(
                "title",
                "New Chat"
            )

        })

    return jsonify({

        "chats": result

    })


# =========================
# OPEN CHAT
# =========================

@app.route("/chat/<chat_id>", methods=["GET"])
def open_chat(chat_id):

    chat_data = get_chat(chat_id)

    if not chat_data:

        return jsonify({

            "error": "Chat not found"

        }), 404

    return jsonify(chat_data)


# =========================
# SEND MESSAGE
# =========================

@app.route("/chat", methods=["POST"])
def chat_with_dava():

    data = request.get_json(silent=True)

    if not data:

        return jsonify({

            "response": "No message received."

        }), 400

    message = str(
        data.get("message", "")
    ).strip()

    chat_id = data.get("chat_id")

    if not message:

        return jsonify({

            "response": "Please type a message."

        }), 400


    # =========================
    # CREATE CHAT IF NEEDED
    # =========================

    if not chat_id:

        chat_data = create_chat()

        chat_id = chat_data["id"]

    else:

        chat_data = get_chat(chat_id)

        if not chat_data:

            chat_data = create_chat()

            chat_id = chat_data["id"]


    # =========================
    # MEMORY COMMAND
    # =========================

    if message.lower() == "/memory":

        memory = load_memory()

        if memory:

            response_text = (
                "Here is what I remember:\n\n"
                + memory
            )

        else:

            response_text = (
                "I don't have anything saved "
                "in memory yet."
            )

        return jsonify({

            "response": response_text,

            "chat_id": chat_id

        })


    # =========================
    # CLEAR MEMORY
    # =========================

    if message.lower() == "/clear-memory":

        save_memory("")

        return jsonify({

            "response": (
                "My saved memory has been cleared."
            ),

            "chat_id": chat_id

        })


    # =========================
    # ADD USER MESSAGE
    # =========================

    chat_data["messages"].append({

        "role": "user",

        "content": message

    })


    # =========================
    # CHAT TITLE
    # =========================

    if chat_data.get("title") == "New Chat":

        title = message[:40]

        if len(message) > 40:

            title += "..."

        chat_data["title"] = title


    # =========================
    # BUILD AI MESSAGES
    # =========================

    messages = []

    memory = load_memory()

    system_message = """
You are DAVA, David's Virtual Assistant.

Your name is DAVA.

Be helpful, friendly, clear and intelligent.

Give simple explanations when the user is learning.

When writing code, provide clean and correct code.

Do not pretend to have abilities you do not have.

Keep responses reasonably concise unless the user asks for details.
"""

    if memory:

        system_message += (
            "\n\nImportant memory about the user:\n"
            + memory
        )

    messages.append({

        "role": "system",

        "content": system_message

    })


    # =========================
    # ADD CHAT HISTORY
    # =========================

    for msg in chat_data["messages"]:

        messages.append({

            "role": msg["role"],

            "content": msg["content"]

        })


    # =========================
    # ASK OLLAMA
    # =========================

    try:

        response = chat(

            model=MODEL,

            messages=messages

        )

        response_text = (
            response["message"]["content"]
        )

    except Exception as error:

        print(
            "OLLAMA ERROR:",
            error
        )

        return jsonify({

            "response": (
                "Sorry, I could not connect "
                "to Ollama.\n\n"
                "Please make sure Ollama is running "
                "and the model "
                "qwen2.5-coder:1.5b "
                "is installed."
            ),

            "chat_id": chat_id,

            "error": str(error)

        }), 500


    # =========================
    # SAVE AI RESPONSE
    # =========================

    chat_data["messages"].append({

        "role": "assistant",

        "content": response_text

    })


    update_chat(chat_data)


    return jsonify({

        "response": response_text,

        "chat_id": chat_id

    })


# =========================
# CLEAR CURRENT CHAT
# =========================

@app.route("/clear-chat", methods=["POST"])
def clear_chat():

    data = request.get_json(
        silent=True
    ) or {}

    chat_id = data.get("chat_id")

    if not chat_id:

        return jsonify({

            "success": False,

            "message": "No chat selected. kindly select"

        }), 400

    chat_data = get_chat(chat_id)

    if not chat_data:

        return jsonify({

            "success": False,

            "message": "Chat not found."

        }), 404

    chat_data["messages"] = []

    update_chat(chat_data)

    return jsonify({

        "success": True

    })


# =========================
# DELETE CHAT
# =========================

@app.route("/delete-chat", methods=["POST"])
def delete_chat():

    data = request.get_json(
        silent=True
    ) or {}

    chat_id = data.get("chat_id")

    if not chat_id:

        return jsonify({

            "success": False,

            "message": "No chat selected."

        }), 400

    chats = get_user_chats()

    new_chats = [

        item for item in chats

        if str(item["id"]) != str(chat_id)

    ]

    if len(new_chats) == len(chats):

        return jsonify({

            "success": False,

            "message": "Chat not found."

        }), 404

    save_user_chats(new_chats)

    return jsonify({

        "success": True

    })


# =========================
# CHAT HISTORY
# =========================

@app.route("/chat-history", methods=["GET"])
def chat_history():

    chats = get_user_chats()

    return jsonify({

        "chats": chats

    })


# =========================
# RUN SERVER
# =========================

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

        host="127.0.0.1",

        port=5000,

        debug=True

    )