from flask import Flask, render_template, request, jsonify, session, redirect
import sqlite3
import os
import uuid
import random
import smtplib

from datetime import datetime, timedelta
from email.message import EmailMessage

from dotenv import load_dotenv

from werkzeug.security import generate_password_hash, check_password_hash
from ollama import chat as ollama_chat

# Gemini
from google import genai
from google.genai import types


# =====================================
# LOAD ENVIRONMENT VARIABLES
# =====================================

load_dotenv()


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
# EMAIL SETTINGS
# =====================================

EMAIL_ADDRESS = os.environ.get(
    "EMAIL_ADDRESS"
)

EMAIL_APP_PASSWORD = os.environ.get(
    "EMAIL_APP_PASSWORD"
)


# =====================================
# GEMINI SETTINGS
# =====================================

GEMINI_API_KEY = os.environ.get(
    "GEMINI_API_KEY"
)

GEMINI_MODEL = os.environ.get(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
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


    # =================================
    # MIGRATE OLD DATABASE
    # =================================

    try:

        connection.execute("""
            ALTER TABLE users
            ADD COLUMN email_verified
            INTEGER DEFAULT 0
        """)

    except sqlite3.OperationalError:

        pass


    try:

        connection.execute("""
            ALTER TABLE users
            ADD COLUMN verification_code TEXT
        """)

    except sqlite3.OperationalError:

        pass


    try:

        connection.execute("""
            ALTER TABLE users
            ADD COLUMN verification_expires TEXT
        """)

    except sqlite3.OperationalError:

        pass


    # =================================
    # EXISTING USERS
    #
    # Users created before email
    # verification was added remain
    # verified so they are not locked out.
    # =================================

    connection.execute("""
        UPDATE users
        SET email_verified = 1
        WHERE email_verified = 0
        AND verification_code IS NULL
    """)


    connection.commit()

    connection.close()


# =====================================
# CREATE DATABASE WHEN APP STARTS
#
# Important for Render/Gunicorn.
# =====================================

create_database()


# =====================================
# IN-MEMORY CHAT STORE
# =====================================

# Guests:
# Temporary chats only.
#
# Logged-in users:
# Chats belong to their account
# during the running server.
#
# Later we can move these into SQLite
# for permanent chat history.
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
# EMAIL VERIFICATION
# =====================================

def generate_verification_code():

    return str(
        random.randint(
            100000,
            999999
        )
    )


def send_verification_email(
    recipient_email,
    verification_code
):

    if not EMAIL_ADDRESS:

        raise Exception(
            "EMAIL_ADDRESS is missing."
        )


    if not EMAIL_APP_PASSWORD:

        raise Exception(
            "EMAIL_APP_PASSWORD is missing."
        )


    message = EmailMessage()

    message["Subject"] = (
        "DAVA Email Verification Code"
    )

    message["From"] = EMAIL_ADDRESS

    message["To"] = recipient_email


    message.set_content(
        f"""
Hello,

Welcome to DAVA - David's Virtual Assistant.

Your email verification code is:

{verification_code}

This code will expire in 10 minutes.

If you did not create a DAVA account,
you can ignore this email.

Regards,
DAVA
"""
    )


    with smtplib.SMTP(
        "smtp.gmail.com",
        587
    ) as server:

        server.starttls()

        server.login(
            EMAIL_ADDRESS,
            EMAIL_APP_PASSWORD
        )

        server.send_message(
            message
        )


# =====================================
# DAVA SYSTEM PROMPT
# =====================================

DAVA_SYSTEM_PROMPT = """
You are DAVA, David's Virtual Assistant.

You are a helpful, friendly, intelligent,
patient, respectful, and beginner-friendly
AI assistant.

Your job is to help users understand things,
solve problems, learn programming, write and
improve code, debug errors, and answer general
questions.

Always explain difficult topics in simple language.

When helping beginners, break explanations into
clear steps and use simple examples.

When providing code, make the code easy to
understand and explain the important parts.

Do not make explanations unnecessarily complicated.

If the user makes a mistake, correct them politely
and explain the correct approach.

Be conversational and natural.

Do not repeatedly say "Hello from DAVA" unless
the user is actually greeting you.

If you do not know something, be honest instead
of making information up.

For programming questions, support Python,
HTML, CSS, JavaScript, Flask, Git, GitHub,
databases, and other common beginner
programming topics.

Remember that you are DAVA, David's Virtual
Assistant.

Your purpose is to provide useful, clear,
and practical assistance.

Speak naturally and confidently.

Keep simple questions concise, but provide
detailed answers when the user asks for more
explanation.

Focus on practical solutions rather than
unnecessary theory.
"""


# =====================================
# ASK GEMINI
# =====================================

def ask_gemini(messages):

    if not GEMINI_API_KEY:

        raise Exception(
            "GEMINI_API_KEY is not configured."
        )


    client = genai.Client(
        api_key=GEMINI_API_KEY
    )


    gemini_contents = []


    for message in messages:

        role = message["role"]

        content = message["content"]


        if role == "assistant":

            gemini_role = "model"

        else:

            gemini_role = "user"


        gemini_contents.append(
            types.Content(
                role=gemini_role,
                parts=[
                    types.Part.from_text(
                        text=content
                    )
                ]
            )
        )


    response = client.models.generate_content(

        model=GEMINI_MODEL,

        contents=gemini_contents,

        config=types.GenerateContentConfig(

            system_instruction=DAVA_SYSTEM_PROMPT

        )
    )


    if not response.text:

        raise Exception(
            "Gemini returned an empty response."
        )


    return response.text


# =====================================
# ASK OLLAMA
# =====================================

def ask_ollama(messages):

    ollama_response = ollama_chat(

        model=os.environ.get(
            "OLLAMA_MODEL",
            "qwen2.5-coder:1.5b"
        ),

        messages=messages

    )


    return ollama_response[
        "message"
    ][
        "content"
    ]


# =====================================
# ASK DAVA
# =====================================

def ask_dava(messages):

    # =================================
    # RENDER / CLOUD
    #
    # If GEMINI_API_KEY exists,
    # use Gemini.
    # =================================

    if GEMINI_API_KEY:

        return ask_gemini(
            messages
        )


    # =================================
    # LOCAL COMPUTER
    #
    # If there is no Gemini key,
    # continue using local Ollama.
    # =================================

    return ask_ollama(
        messages
    )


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


    # =================================
    # GENERATE VERIFICATION CODE
    # =================================

    verification_code = (
        generate_verification_code()
    )


    verification_expires = (
        datetime.utcnow()
        + timedelta(minutes=10)
    ).isoformat()


    password_hash = (
        generate_password_hash(password)
    )


    connection = get_db()


    # =================================
    # CHECK EXISTING EMAIL
    # =================================

    existing_user = connection.execute(
        """
        SELECT id
        FROM users
        WHERE email = ?
        """,
        (email,)
    ).fetchone()


    if existing_user:

        connection.close()

        return render_template(
            "register.html",
            error=(
                "An account with this "
                "email already exists."
            )
        )


    # =================================
    # CREATE UNVERIFIED USER
    # =================================

    try:

        connection.execute(
            """
            INSERT INTO users
            (
                name,
                email,
                password,
                email_verified,
                verification_code,
                verification_expires
            )
            VALUES
            (?, ?, ?, 0, ?, ?)
            """,
            (
                name,
                email,
                password_hash,
                verification_code,
                verification_expires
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


    # =================================
    # SEND VERIFICATION EMAIL
    # =================================

    try:

        send_verification_email(
            email,
            verification_code
        )


    except Exception as error:

        print(
            "EMAIL ERROR:",
            error
        )


        # Delete account if email
        # could not be sent.

        connection = get_db()

        connection.execute(
            """
            DELETE FROM users
            WHERE email = ?
            """,
            (email,)
        )

        connection.commit()

        connection.close()


        return render_template(
            "register.html",
            error=(
                "We could not send the "
                "verification email. "
                "Please check the email "
                "settings and try again."
            )
        )


    # =================================
    # REMEMBER EMAIL FOR VERIFICATION
    # =================================

    session["verification_email"] = email


    return redirect(
        "/verify-email"
    )


# =====================================
# VERIFY EMAIL PAGE
# =====================================

@app.route("/verify-email")
def verify_email_page():

    email = session.get(
        "verification_email"
    )


    if not email:

        return redirect(
            "/register"
        )


    return render_template(
        "verify_email.html",
        email=email
    )


# =====================================
# VERIFY EMAIL
# =====================================

@app.route(
    "/verify-email",
    methods=["POST"]
)
def verify_email():

    email = session.get(
        "verification_email"
    )


    if not email:

        return redirect(
            "/register"
        )


    code = request.form.get(
        "code",
        ""
    ).strip()


    if not code:

        return render_template(
            "verify_email.html",
            email=email,
            error=(
                "Please enter the "
                "verification code."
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


    if user is None:

        connection.close()

        return redirect(
            "/register"
        )


    # =================================
    # CHECK CODE
    # =================================

    if user["verification_code"] != code:

        connection.close()

        return render_template(
            "verify_email.html",
            email=email,
            error=(
                "Incorrect verification code."
            )
        )


    # =================================
    # CHECK EXPIRATION
    # =================================

    try:

        expiration = datetime.fromisoformat(
            user["verification_expires"]
        )


        if datetime.utcnow() > expiration:

            connection.close()

            return render_template(
                "verify_email.html",
                email=email,
                error=(
                    "This verification code "
                    "has expired. Please "
                    "register again."
                )
            )


    except Exception:

        connection.close()

        return render_template(
            "verify_email.html",
            email=email,
            error=(
                "The verification code "
                "is invalid."
            )
        )


    # =================================
    # VERIFY USER
    # =================================

    connection.execute(
        """
        UPDATE users
        SET
            email_verified = 1,
            verification_code = NULL,
            verification_expires = NULL
        WHERE email = ?
        """,
        (email,)
    )


    connection.commit()

    connection.close()


    session.pop(
        "verification_email",
        None
    )


    return redirect(
        "/login?verified=1"
    )


# =====================================
# LOGIN PAGE
# =====================================

@app.route("/login")
def login_page():

    if is_logged_in():

        return redirect("/")


    verified = request.args.get(
        "verified"
    )


    return render_template(
        "login.html",
        verified=verified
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


    # =================================
    # CHECK EMAIL VERIFICATION
    # =================================

    if not user["email_verified"]:

        session["verification_email"] = email

        return render_template(
            "login.html",
            error=(
                "Please verify your email "
                "before logging in."
            )
        )


    # =================================
    # CHECK PASSWORD
    # =================================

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
    # REMOVE GUEST ID AFTER LOGIN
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

    # Guests are allowed to create
    # temporary chats.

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
    # SAVE USER MESSAGE TEMPORARILY
    # =================================

    chat["messages"].append({

        "role": "user",

        "content": user_message

    })


    # =================================
    # BUILD CONVERSATION
    # =================================

    messages_for_ai = []


    for message in chat["messages"]:

        messages_for_ai.append({

            "role": message["role"],

            "content": message["content"]

        })


    # =================================
    # ASK DAVA
    # =================================

    try:

        bot_reply = ask_dava(
            messages_for_ai
        )


    except Exception as error:

        print(
            "AI ERROR:",
            error
        )


        bot_reply = (
            "Sorry, I couldn't connect to "
            "my AI model right now. Please "
            "try again."
        )


    # =================================
    # SAVE DAVA MESSAGE
    # =================================

    chat["messages"].append({

        "role": "assistant",

        "content": bot_reply

    })


    # =================================
    # UPDATE CHAT TITLE
    # =================================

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


    # =================================
    # RETURN RESPONSE
    # =================================

    return jsonify({

        "chat_id": chat["id"],

        "title": chat["title"],

        "response": bot_reply

    })


# =====================================
# START DAVA
# =====================================

if __name__ == "__main__":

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