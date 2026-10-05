from flask import Flask, render_template, request, jsonify, session, redirect
import sqlite3
import os
import uuid

from werkzeug.security import generate_password_hash, check_password_hash
from ollama import chat as ollama_chat


# =====================================
# DAVA FLASK APP
# =====================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "DAVA_SECRET_KEY",
    "dava_secret_key_for_session"
)

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

DATABASE = os.path.join(
    BASE_DIR,
    "dava.db"
)


# =====================================
# DATABASE
# =====================================

def get_db():

    connection = sqlite3.connect(
        DATABASE
    )

    connection.row_factory = sqlite3.Row

    connection.execute(
    "PRAGMA foreign_keys = ON"
)
    

    return connection


def create_database():

    connection = get_db()

    # =================================
    # USERS TABLE
    # =================================

    connection.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    email_verified INTEGER DEFAULT 0,
    verification_code TEXT,
    verification_expires TEXT
)
    """)

    connection.commit()


    # =====================================
    # EMAIL VERIFICATION COLUMNS
    # =====================================

    try:
        connection.execute(
            """
            ALTER TABLE users
            ADD COLUMN email_verified INTEGER DEFAULT 0
            """
        )
    except sqlite3.OperationalError:
        pass


    try:
        connection.execute(
            """
            ALTER TABLE users
            ADD COLUMN verification_code TEXT
            """
        )
    except sqlite3.OperationalError:
        pass


    try:
        connection.execute(
            """
            ALTER TABLE users
            ADD COLUMN verification_expires TEXT
            """
        )
    except sqlite3.OperationalError:
        pass


    connection.commit()


    connection.close()

# =====================================
# IN-MEMORY CHAT STORE
# =====================================

chats_db = {}


def get_chat_owner_key():

    # =================================
    # LOGGED-IN USER
    # =================================

    if "user_id" in session:

        return f"user_{session['user_id']}"


    # =================================
    # GUEST USER
    # =================================

    if "guest_id" not in session:

        session["guest_id"] = str(
            uuid.uuid4()
        )

    return f"guest_{session['guest_id']}"


def get_current_chats():

    owner_key = get_chat_owner_key()

    if owner_key not in chats_db:

        chats_db[owner_key] = []

    return chats_db[owner_key]


def is_logged_in():

    return "user_id" in session


# =====================================
# HOME
# =====================================

@app.route("/")
def index():

    return render_template(
        "index.html",
        logged_in=is_logged_in()
    )


# =====================================
# REGISTER PAGE
# =====================================

@app.route("/register")
def register_page():

    if is_logged_in():

        return redirect("/")

    return render_template(
        "register.html"
    )


# =====================================
# REGISTER USER
# =====================================

@app.route(
    "/register",
    methods=["POST"]
)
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


    # =================================
    # VALIDATION
    # =================================

    if (
        not name
        or not email
        or not password
    ):

        return render_template(
            "register.html",
            error="Please fill in all fields."
        )


    if len(password) < 6:

        return render_template(
            "register.html",
            error=(
                "Password must be at least "
                "6 characters."
            )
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
            error=(
                "An account with this "
                "email already exists."
            )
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

    return render_template(
        "login.html"
    )


# =====================================
# LOGIN USER
# =====================================

@app.route(
    "/login",
    methods=["POST"]
)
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
            error=(
                "Please enter your "
                "email and password."
            )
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


    # =================================
    # Remove guest identity after login
    # =================================

    session.pop(
        "guest_id",
        None
    )


    return redirect("/")


# =====================================
# LOGOUT
# =====================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")


# =====================================
# CURRENT USER
# =====================================

@app.route("/api/user")
def current_user():

    if not is_logged_in():

        return jsonify({
            "logged_in": False,
            "guest": True
        })


    return jsonify({

        "logged_in": True,

        "guest": False,

        "id": session["user_id"],

        "name": session["user_name"],

        "email": session["user_email"]

    })


# =====================================
# GET CHATS
# =====================================

@app.route(
    "/api/chats",
    methods=["GET"]
)
def get_chats():

    chats = get_current_chats()


    summary = [

        {
            "id": chat["id"],
            "title": chat["title"]
        }

        for chat in chats

    ]


    return jsonify({

        "chats": summary

    })


# =====================================
# CREATE CHAT
# =====================================

@app.route(
    "/api/chats/new",
    methods=["POST"]
)
def new_chat():

    chats = get_current_chats()


    if chats:

        new_id = max(

            chat["id"]

            for chat in chats

        ) + 1

    else:

        new_id = 1


    new_item = {

        "id": new_id,

        "title": "New Chat",

        "messages": []

    }


    chats.append(
        new_item
    )


    return jsonify(
        new_item
    )


# =====================================
# GET CHAT HISTORY
# =====================================

@app.route(
    "/api/chats/<int:chat_id>",
    methods=["GET"]
)
def get_chat_history(chat_id):

    chats = get_current_chats()


    chat = next(

        (

            chat

            for chat in chats

            if chat["id"] == chat_id

        ),

        None

    )


    if chat:

        return jsonify(
            chat
        )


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

    owner_key = get_chat_owner_key()

    chats = get_current_chats()


    original_length = len(
        chats
    )


    chats_db[owner_key] = [

        chat

        for chat in chats

        if chat["id"] != chat_id

    ]


    if len(
        chats_db[owner_key]
    ) == original_length:

        return jsonify({

            "error": "Chat not found"

        }), 404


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

    data = request.get_json() or {}

    user_message = data.get(
        "message",
        ""
    ).strip()

    chat_id = data.get(
        "chat_id"
    )


    # =================================
    # CHECK MESSAGE
    # =================================

    if not user_message:

        return jsonify({
            "error": "Empty message"
        }), 400


    chats = get_current_chats()


    # =================================
    # CONVERT CHAT ID
    # =================================

    try:

        if chat_id is not None:

            chat_id = int(
                chat_id
            )

    except (
        TypeError,
        ValueError
    ):

        chat_id = None


    # =================================
    # FIND CHAT
    # =================================

    chat = next(

        (
            existing_chat

            for existing_chat in chats

            if existing_chat["id"] == chat_id

        ),

        None

    )


    # =================================
    # CREATE CHAT IF NEEDED
    # =================================

    if not chat:

        if chats:

            new_id = max(
                existing_chat["id"]
                for existing_chat in chats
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


        chats.append(
            chat
        )


    # =================================
    # SAVE USER MESSAGE
    # =================================

    chat["messages"].append({

        "role": "user",

        "content": user_message

    })


    # =====================================
    # SEND CONVERSATION TO OLLAMA
    # =====================================

    try:

        messages_for_ollama = [

            {
                "role": "system",

                "content": (
                    "You are DAVA, David's Virtual Assistant. "
                    "You are a helpful, friendly, intelligent, "
                    "patient, respectful, and beginner-friendly AI assistant. "

                    "Your job is to help users understand things, "
                    "solve problems, learn programming, write and improve code, "
                    "debug errors, and answer general questions. "

                    "Always explain difficult topics in simple language. "
                    "When helping beginners, break the explanation into "
                    "clear steps and use simple examples. "

                    "When providing code, make the code easy to understand "
                    "and explain what the important parts do. "
                    "Do not make explanations unnecessarily complicated. "

                    "If the user makes a mistake, correct them politely "
                    "and explain the correct approach. "

                    "Be conversational and natural. "
                    "Do not repeatedly say 'Hello from DAVA' unless "
                    "the user is actually greeting you. "

                    "If you do not know something, be honest instead of "
                    "making up information. "

                    "For programming questions, support Python, HTML, CSS, "
                    "JavaScript, Flask, Git, GitHub, databases, and other "
                    "common beginner programming topics. "

                    "Remember that you are DAVA, David's Virtual Assistant, "
                    "and your purpose is to provide useful, clear, and "
                    "practical assistance. "

                    "Speak naturally and confidently. "
                    "Keep simple questions concise, but provide detailed "
                    "answers when the user asks for more explanation. "
                    "Focus on practical solutions rather than unnecessary theory."
                )

            }

        ]


        # =====================================
        # ADD CHAT HISTORY
        # =====================================

        for message in chat["messages"]:

            messages_for_ollama.append({

                "role": message["role"],

                "content": message["content"]

            })


        # =====================================
        # ASK OLLAMA
        # =====================================

        ollama_response = ollama_chat(

            model="qwen2.5-coder:1.5b",

            messages=messages_for_ollama

        )


        bot_reply = ollama_response["message"]["content"]


    except Exception as error:

        print(
            "OLLAMA ERROR:",
            error
        )

        bot_reply = (
            "Sorry, I couldn't connect to my "
            "local AI model. Please make sure "
            "Ollama is running and the model "
            "`qwen2.5-coder:1.5b` is installed."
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

    if len(
        chat["messages"]
    ) <= 2:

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
    # SAVE DAVA MESSAGE
    # =====================================

    chat["messages"].append({

        "role": "assistant",

        "content": bot_reply

    })


    # =====================================
    # UPDATE TITLE
    # =====================================

    if len(
        chat["messages"]
    ) <= 2:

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

    print(
        "==================================="
    )

    print(
        " DAVA - David's Virtual Assistant"
    )

    print(
        "==================================="
    )

    print("")

    print(
        "Database ready."
    )

    print(
        "Starting DAVA..."
    )

    print("")


    app.run(

        debug=True,

        port=5000

    )