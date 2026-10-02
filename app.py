from flask import Flask, render_template, request, jsonify, session, redirect
import sqlite3
import os

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from ollama import Client


# =====================================
# DAVA FLASK APP
# =====================================

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "dava.db")

load_dotenv()


# =====================================
# SECRET KEY
# =====================================

app.secret_key = os.getenv(
    "DAVA_SECRET_KEY",
    "development-secret-key"
)


# =====================================
# OLLAMA CONFIGURATION
# =====================================

OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY")


if OLLAMA_API_KEY:

    # =================================
    # PRODUCTION / RENDER
    # =================================

    print("=====================================")
    print("OLLAMA MODE: CLOUD")
    print("=====================================")

    ollama_client = Client(
        host="https://ollama.com",
        headers={
            "Authorization": "Bearer " + OLLAMA_API_KEY
        }
    )

    MODEL = "gpt-oss:20b"

else:

    # =================================
    # LOCAL COMPUTER
    # =================================

    print("=====================================")
    print("OLLAMA MODE: LOCAL")
    print("=====================================")

    ollama_client = Client(
        host="http://localhost:11434"
    )

    MODEL = "qwen2.5-coder:1.5b"


# =====================================
# DAVA SYSTEM PROMPT
# =====================================

SYSTEM_PROMPT = """
You are DAVA, David's Virtual Assistant.

You are a helpful AI assistant designed especially for beginners
learning programming and technology.

Your main areas of help are:
- Python
- HTML
- CSS
- JavaScript
- Flask
- Git
- GitHub
- Debugging
- Web development
- Beginner computer and technology questions

When explaining programming:

1. Use simple English.
2. Give clear numbered steps when useful.
3. Give practical examples.
4. Explain errors clearly.
5. Avoid unnecessary complexity.
6. When giving code, make it easy for a beginner to copy and use.
7. If the user provides code, carefully inspect it before suggesting changes.
8. When fixing code, provide complete replacement code when appropriate.
9. Do not unnecessarily change working parts of the user's project.
10. Be patient when explaining difficult programming concepts.

Be friendly, patient, respectful, and helpful.

Your name is DAVA.
Your full name is David's Virtual Assistant.

You may receive saved information about the current user.
Use that information only when it is relevant to the conversation.
"""


# =====================================
# DATABASE
# =====================================

def get_db():

    connection = sqlite3.connect(DATABASE)

    connection.row_factory = sqlite3.Row

    connection.execute(
        "PRAGMA foreign_keys = ON"
    )

    # =================================
    # USERS TABLE
    # =================================

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    # =================================
    # CHATS TABLE
    # =================================

    connection.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (user_id)
                REFERENCES users(id)
                ON DELETE CASCADE
        )
    """)

    # =================================
    # MESSAGES TABLE
    # =================================

    connection.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (chat_id)
                REFERENCES chats(id)
                ON DELETE CASCADE
        )
    """)

    # =================================
    # MEMORIES TABLE
    # =================================

    connection.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (user_id)
                REFERENCES users(id)
                ON DELETE CASCADE
        )
    """)

    connection.commit()

    return connection


# =====================================
# INITIALIZE DATABASE
# =====================================

def create_database():

    connection = get_db()

    tables = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        ORDER BY name
        """
    ).fetchall()

    print("=====================================")
    print("DATABASE INITIALIZATION")
    print("=====================================")
    print("Database path:", DATABASE)
    print("Database exists:", os.path.exists(DATABASE))
    print(
        "Tables:",
        [table["name"] for table in tables]
    )
    print("=====================================")

    connection.commit()
    connection.close()


create_database()


# =====================================
# LOGIN CHECK
# =====================================

def is_logged_in():

    return "user_id" in session


# =====================================
# MEMORY FUNCTIONS
# =====================================

def get_memory(user_id):

    connection = get_db()

    rows = connection.execute(
        """
        SELECT id, content
        FROM memories
        WHERE user_id = ?
        ORDER BY id ASC
        """,
        (user_id,)
    ).fetchall()

    connection.close()

    return [
        {
            "id": row["id"],
            "content": row["content"]
        }
        for row in rows
    ]


def add_memory(user_id, content):

    connection = get_db()

    connection.execute(
        """
        INSERT INTO memories
            (user_id, content)
        VALUES
            (?, ?)
        """,
        (
            user_id,
            content
        )
    )

    connection.commit()

    connection.close()


def delete_memory(user_id, memory_id):

    connection = get_db()

    connection.execute(
        """
        DELETE FROM memories
        WHERE id = ?
        AND user_id = ?
        """,
        (
            memory_id,
            user_id
        )
    )

    connection.commit()

    connection.close()


def clear_memory(user_id):

    connection = get_db()

    connection.execute(
        """
        DELETE FROM memories
        WHERE user_id = ?
        """,
        (user_id,)
    )

    connection.commit()

    connection.close()


def memory_text(user_id):

    memories = get_memory(user_id)

    if not memories:

        return ""

    return "\n".join(
        f"- {item['content']}"
        for item in memories
    )


# =====================================
# CHAT FUNCTIONS
# =====================================

def create_chat(user_id, title="New Chat"):

    connection = get_db()

    cursor = connection.execute(
        """
        INSERT INTO chats
            (user_id, title)
        VALUES
            (?, ?)
        """,
        (
            user_id,
            title
        )
    )

    connection.commit()

    chat_id = cursor.lastrowid

    connection.close()

    return chat_id


def get_user_chat(chat_id, user_id):

    connection = get_db()

    current_chat = connection.execute(
        """
        SELECT *
        FROM chats
        WHERE id = ?
        AND user_id = ?
        """,
        (
            chat_id,
            user_id
        )
    ).fetchone()

    connection.close()

    return current_chat


def get_chat_messages(chat_id):

    connection = get_db()

    messages = connection.execute(
        """
        SELECT role, content
        FROM messages
        WHERE chat_id = ?
        ORDER BY id ASC
        """,
        (chat_id,)
    ).fetchall()

    connection.close()

    return [
        {
            "role": message["role"],
            "content": message["content"]
        }
        for message in messages
    ]


def save_message(chat_id, role, content):

    connection = get_db()

    connection.execute(
        """
        INSERT INTO messages
            (chat_id, role, content)
        VALUES
            (?, ?, ?)
        """,
        (
            chat_id,
            role,
            content
        )
    )

    connection.execute(
        """
        UPDATE chats
        SET updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (chat_id,)
    )

    connection.commit()

    connection.close()


def update_chat_title(chat_id, title):

    connection = get_db()

    connection.execute(
        """
        UPDATE chats
        SET title = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            title,
            chat_id
        )
    )

    connection.commit()

    connection.close()


# =====================================
# HOME
# =====================================

@app.route("/")
def index():

    if not is_logged_in():

        return redirect("/login")

    return render_template("index.html")


# =====================================
# REGISTER PAGE
# =====================================

@app.route("/register")
def register_page():

    if is_logged_in():

        return redirect("/")

    return render_template("register.html")


# =====================================
# REGISTER
# =====================================

@app.route("/register", methods=["POST"])
def register():

    name = request.form.get(
        "name",
        ""
    ).strip()

    email = request.form.get(
        "email",
        ""
    ).strip().lower()

    password = request.form.get(
        "password",
        ""
    )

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

    password_hash = generate_password_hash(
        password
    )

    connection = get_db()

    try:

        connection.execute(
            """
            INSERT INTO users
                (name, email, password)
            VALUES
                (?, ?, ?)
            """,
            (
                name,
                email,
                password_hash
            )
        )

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

    if is_logged_in():

        return redirect("/")

    return render_template("login.html")


# =====================================
# LOGIN
# =====================================

@app.route("/login", methods=["POST"])
def login():

    email = request.form.get(
        "email",
        ""
    ).strip().lower()

    password = request.form.get(
        "password",
        ""
    )

    if not email or not password:

        return render_template(
            "login.html",
            error="Please enter your email and password."
        )

    connection = get_db()

    user = connection.execute(
        """
        SELECT *
        FROM users
        WHERE email = ?
        """,
        (email,)
    ).fetchone()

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
# CURRENT USER
# =====================================

@app.route("/api/user")
def current_user():

    if not is_logged_in():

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
# GET ALL CHATS
# =====================================

@app.route("/api/chats", methods=["GET"])
def get_chats():

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    connection = get_db()

    chats = connection.execute(
        """
        SELECT id, title
        FROM chats
        WHERE user_id = ?
        ORDER BY updated_at DESC, id DESC
        """,
        (session["user_id"],)
    ).fetchall()

    connection.close()

    return jsonify({
        "chats": [
            {
                "id": item["id"],
                "title": item["title"]
            }
            for item in chats
        ]
    })


# =====================================
# CREATE NEW CHAT
# =====================================

@app.route("/api/chats/new", methods=["POST"])
def new_chat():

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    chat_id = create_chat(
        session["user_id"]
    )

    return jsonify({
        "id": chat_id,
        "title": "New Chat",
        "messages": []
    })


# =====================================
# OPEN CHAT
# =====================================

@app.route(
    "/api/chats/<int:chat_id>",
    methods=["GET"]
)
def get_chat_history(chat_id):

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    current_chat = get_user_chat(
        chat_id,
        session["user_id"]
    )

    if current_chat is None:

        return jsonify({
            "error": "Chat not found"
        }), 404

    messages = get_chat_messages(
        chat_id
    )

    return jsonify({
        "id": current_chat["id"],
        "title": current_chat["title"],
        "messages": messages
    })


# =====================================
# DELETE CHAT
# =====================================

@app.route(
    "/api/chats/<int:chat_id>",
    methods=["DELETE"]
)
def delete_chat(chat_id):

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    current_chat = get_user_chat(
        chat_id,
        session["user_id"]
    )

    if current_chat is None:

        return jsonify({
            "error": "Chat not found"
        }), 404

    connection = get_db()

    connection.execute(
        """
        DELETE FROM chats
        WHERE id = ?
        AND user_id = ?
        """,
        (
            chat_id,
            session["user_id"]
        )
    )

    connection.commit()

    connection.close()

    return jsonify({
        "success": True
    })


# =====================================
# MEMORY API
# =====================================

@app.route(
    "/api/memory",
    methods=["GET"]
)
def get_memory_api():

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    memories = get_memory(
        session["user_id"]
    )

    return jsonify({
        "memories": memories
    })


@app.route(
    "/api/memory",
    methods=["POST"]
)
def add_memory_api():

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    data = request.get_json() or {}

    content = data.get(
        "content",
        ""
    ).strip()

    if not content:

        return jsonify({
            "error": "Memory cannot be empty."
        }), 400

    add_memory(
        session["user_id"],
        content
    )

    return jsonify({
        "success": True,
        "message": "Memory saved."
    })


@app.route(
    "/api/memory/<int:memory_id>",
    methods=["DELETE"]
)
def delete_memory_api(memory_id):

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    delete_memory(
        session["user_id"],
        memory_id
    )

    return jsonify({
        "success": True
    })


@app.route(
    "/api/memory/clear",
    methods=["POST"]
)
def clear_memory_api():

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    clear_memory(
        session["user_id"]
    )

    return jsonify({
        "success": True
    })


# =====================================
# CHAT WITH DAVA
# =====================================

@app.route(
    "/api/chat",
    methods=["POST"]
)
def handle_message():

    if not is_logged_in():

        return jsonify({
            "error": "Not logged in"
        }), 401

    data = request.get_json() or {}

    user_message = data.get(
        "message",
        ""
    ).strip()

    chat_id = data.get(
        "chat_id"
    )

    if not user_message:

        return jsonify({
            "error": "Empty message"
        }), 400

    user_id = session["user_id"]

    # ---------------------------------
    # FIND CHAT
    # ---------------------------------

    current_chat = None

    if chat_id is not None:

        try:

            chat_id = int(chat_id)

        except (TypeError, ValueError):

            chat_id = None

        if chat_id is not None:

            current_chat = get_user_chat(
                chat_id,
                user_id
            )

    # ---------------------------------
    # CREATE CHAT IF NEEDED
    # ---------------------------------

    if current_chat is None:

        chat_id = create_chat(
            user_id
        )

        current_chat = get_user_chat(
            chat_id,
            user_id
        )

    chat_id = current_chat["id"]

    # =================================
    # /MEMORY
    # =================================

    if user_message.lower() == "/memory":

        memories = get_memory(user_id)

        if memories:

            bot_reply = (
                "Here is what I remember about you:\n\n"
            )

            for number, item in enumerate(
                memories,
                start=1
            ):

                bot_reply += (
                    f"{number}. {item['content']}\n"
                )

        else:

            bot_reply = (
                "My memory is currently empty.\n\n"
                "You can save something by typing:\n"
                "/remember Your information here"
            )

        save_message(
            chat_id,
            "user",
            user_message
        )

        save_message(
            chat_id,
            "assistant",
            bot_reply
        )

        return jsonify({
            "chat_id": chat_id,
            "title": current_chat["title"],
            "response": bot_reply
        })

    # =================================
    # /REMEMBER
    # =================================

    if user_message.lower().startswith(
        "/remember "
    ):

        memory_content = (
            user_message[10:].strip()
        )

        if not memory_content:

            bot_reply = (
                "Please tell me what you want me to remember."
            )

        else:

            add_memory(
                user_id,
                memory_content
            )

            bot_reply = (
                "Got it. I'll remember that. 🧠"
            )

        save_message(
            chat_id,
            "user",
            user_message
        )

        save_message(
            chat_id,
            "assistant",
            bot_reply
        )

        return jsonify({
            "chat_id": chat_id,
            "title": current_chat["title"],
            "response": bot_reply
        })

    # =================================
    # /CLEAR-MEMORY
    # =================================

    if user_message.lower() == "/clear-memory":

        clear_memory(
            user_id
        )

        bot_reply = (
            "Your saved memory has been cleared. 🧠"
        )

        save_message(
            chat_id,
            "user",
            user_message
        )

        save_message(
            chat_id,
            "assistant",
            bot_reply
        )

        return jsonify({
            "chat_id": chat_id,
            "title": current_chat["title"],
            "response": bot_reply
        })

    # =================================
    # /FORGET
    # =================================

    if user_message.lower().startswith(
        "/forget "
    ):

        text_to_forget = (
            user_message[8:].strip().lower()
        )

        memories = get_memory(user_id)

        removed = False

        for item in memories:

            if item["content"].lower() == text_to_forget:

                delete_memory(
                    user_id,
                    item["id"]
                )

                removed = True

                break

        if removed:

            bot_reply = (
                "Done. I forgot that memory. 🧠"
            )

        else:

            bot_reply = (
                "I couldn't find that exact memory."
            )

        save_message(
            chat_id,
            "user",
            user_message
        )

        save_message(
            chat_id,
            "assistant",
            bot_reply
        )

        return jsonify({
            "chat_id": chat_id,
            "title": current_chat["title"],
            "response": bot_reply
        })

    # =================================
    # GET CHAT HISTORY
    # =================================

    previous_messages = get_chat_messages(
        chat_id
    )

    # =================================
    # BUILD OLLAMA MESSAGES
    # =================================

    ollama_messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    # ---------------------------------
    # ADD USER MEMORY
    # ---------------------------------

    saved_memory = memory_text(
        user_id
    )

    if saved_memory:

        ollama_messages.append({
            "role": "system",
            "content": (
                "These are saved memories about the current user. "
                "Use them only when relevant:\n\n"
                + saved_memory
            )
        })

    # ---------------------------------
    # ADD CHAT HISTORY
    # ---------------------------------

    for message in previous_messages[-20:]:

        ollama_messages.append({
            "role": message["role"],
            "content": message["content"]
        })

    # ---------------------------------
    # ADD NEW USER MESSAGE
    # ---------------------------------

    ollama_messages.append({
        "role": "user",
        "content": user_message
    })

    # =================================
    # ASK OLLAMA
    # =================================

    try:

        response = ollama_client.chat(
            model=MODEL,
            messages=ollama_messages
        )

        bot_reply = (
            response["message"]["content"]
            .strip()
        )

    except Exception as error:

        print("")
        print("=====================================")
        print("OLLAMA ERROR")
        print("=====================================")
        print(repr(error))
        print("=====================================")
        print("")

        return jsonify({
            "error": (
                "DAVA could not connect to the AI service. "
                "Please try again."
            ),
            "details": str(error)
        }), 500

    # =================================
    # SAVE USER MESSAGE
    # =================================

    save_message(
        chat_id,
        "user",
        user_message
    )

    # =================================
    # SAVE DAVA RESPONSE
    # =================================

    save_message(
        chat_id,
        "assistant",
        bot_reply
    )

    # =================================
    # UPDATE CHAT TITLE
    # =================================

    if len(previous_messages) == 0:

        title = (
            user_message[:30]
            + (
                "..."
                if len(user_message) > 30
                else ""
            )
        )

        update_chat_title(
            chat_id,
            title
        )

    else:

        title = current_chat["title"]

    # =================================
    # RETURN RESPONSE
    # =================================

    return jsonify({
        "chat_id": chat_id,
        "title": title,
        "response": bot_reply
    })


# =====================================
# START SERVER
# =====================================

if __name__ == "__main__":

    print("")
    print("=====================================")
    print("DAVA IS STARTING")
    print("=====================================")
    print(f"Model: {MODEL}")
    print(f"Database: {DATABASE}")

    if OLLAMA_API_KEY:
        print("AI Service: Ollama Cloud")
    else:
        print("AI Service: Local Ollama")

    print("URL: http://127.0.0.1:5000")
    print("=====================================")
    print("")

    app.run(
        debug=True,
        port=5000
    )
