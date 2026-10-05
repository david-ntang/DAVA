from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    session,
    redirect
)

import sqlite3
import os
import uuid
import random
import smtplib

from datetime import datetime, timedelta
from email.message import EmailMessage

from dotenv import load_dotenv

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from ollama import Client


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
# DATABASE
# =====================================

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

DATABASE = os.path.join(
    BASE_DIR,
    "dava.db"
)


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


    # =================================
    # ADD EMAIL VERIFICATION COLUMNS
    # TO EXISTING DATABASE
    # =================================

    try:

        connection.execute(
            """
            ALTER TABLE users
            ADD COLUMN email_verified
            INTEGER DEFAULT 0
            """
        )

    except sqlite3.OperationalError:

        pass


    try:

        connection.execute(
            """
            ALTER TABLE users
            ADD COLUMN verification_code
            TEXT
            """
        )

    except sqlite3.OperationalError:

        pass


    try:

        connection.execute(
            """
            ALTER TABLE users
            ADD COLUMN verification_expires
            TEXT
            """
        )

    except sqlite3.OperationalError:

        pass


    # =================================
    # EXISTING USERS
    # =================================
    #
    # Users that already existed before
    # email verification was added are
    # treated as verified.
    #
    # New users created from now on will
    # start as unverified.

    connection.execute(
        """
        UPDATE users
        SET email_verified = 1
        WHERE verification_code IS NULL
        AND email_verified = 0
        """
    )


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

    connection.close()


# =====================================
# EMAIL VERIFICATION FUNCTIONS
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
            "EMAIL_ADDRESS is missing "
            "from .env"
        )


    if not EMAIL_APP_PASSWORD:

        raise Exception(
            "EMAIL_APP_PASSWORD is missing "
            "from .env"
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
# OLLAMA
# =====================================

OLLAMA_HOST = os.environ.get(
    "OLLAMA_HOST",
    "http://127.0.0.1:11434"
)

OLLAMA_MODEL = os.environ.get(
    "OLLAMA_MODEL",
    "qwen2.5-coder:1.5b"
)

ollama_client = Client(
    host=OLLAMA_HOST
)


# =====================================
# TEMPORARY CHAT STORE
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
            error=(
                "Please fill in all fields."
            )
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
        generate_password_hash(
            password
        )
    )


    connection = get_db()


    # =================================
    # CHECK EXISTING EMAIL
    # =================================

    existing_user = connection.execute(
        """
        SELECT *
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
                (?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                email,
                password_hash,
                0,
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


        # Remove account if email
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
    # SAVE EMAIL IN SESSION
    # =================================

    session["verification_email"] = (
        email
    )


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
# VERIFY EMAIL CODE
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

        return render_template(
            "verify_email.html",
            email=email,
            error=(
                "Account not found."
            )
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

        expires_at = datetime.fromisoformat(
            user["verification_expires"]
        )

    except Exception:

        connection.close()

        return render_template(
            "verify_email.html",
            email=email,
            error=(
                "Verification code is invalid. "
                "Please register again."
            )
        )


    if datetime.utcnow() > expires_at:

        connection.close()

        return render_template(
            "verify_email.html",
            email=email,
            error=(
                "This verification code "
                "has expired. Please register "
                "again."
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


    # Remove verification session.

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
                "Please enter your email "
                "and password."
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
            error=(
                "Invalid email or password."
            )
        )


    # =================================
    # CHECK EMAIL VERIFICATION
    # =================================

    if not user["email_verified"]:

        session[
            "verification_email"
        ] = email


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
            error=(
                "Invalid email or password."
            )
        )


    # =================================
    # LOGIN USER
    # =================================

    session["user_id"] = user["id"]

    session["user_name"] = user["name"]

    session["user_email"] = user["email"]


    # Remove guest ID.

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
# GET CURRENT USER
# =====================================

@app.route("/api/user")
def current_user():

    if "user_id" in session:

        return jsonify({

            "logged_in": True,

            "id": session[
                "user_id"
            ],

            "name": session[
                "user_name"
            ],

            "email": session[
                "user_email"
            ]

        })


    return jsonify({

        "logged_in": False,

        "guest": True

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
# NEW CHAT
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

        "title": (
            f"New Chat {new_id}"
        ),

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
def get_chat_history(
    chat_id
):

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
def delete_chat(
    chat_id
):

    chats = get_current_chats()


    original_length = len(
        chats
    )


    owner_key = (
        get_chat_owner_key()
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
# ASK DAVA / AI CHAT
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
    # FIND EXISTING CHAT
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

                    if len(
                        user_message
                    ) > 20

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


    # =================================
    # BUILD CONVERSATION
    # =================================

    ollama_messages = [

        {

            "role": "system",

            "content": """

You are DAVA, David's Virtual Assistant.

DAVA means David's Virtual Assistant.

You are a helpful AI assistant designed
especially for beginners learning:

- Python
- HTML
- CSS
- JavaScript
- Flask
- Git
- GitHub
- Programming
- Web development
- Debugging

Give clear and simple explanations.

When providing code, make it easy for
a beginner to understand.

Do not unnecessarily make answers
complicated.

If the user asks something outside
programming, you can still answer
helpfully.

Be friendly, respectful and natural.

"""

        }

    ]


    # =================================
    # ADD CHAT HISTORY
    # =================================

    for message in chat["messages"]:

        ollama_messages.append({

            "role": message["role"],

            "content": message["content"]

        })


    # =================================
    # ASK OLLAMA
    # =================================

    try:

        response = ollama_client.chat(

            model=OLLAMA_MODEL,

            messages=ollama_messages

        )


        bot_reply = (
            response["message"]["content"]
        )


    except Exception as error:

        print(
            "OLLAMA ERROR:",
            error
        )


        # Remove failed user message.

        if chat["messages"]:

            last_message = (
                chat["messages"][-1]
            )


            if (

                last_message["role"]
                == "user"

                and

                last_message["content"]
                == user_message

            ):

                chat["messages"].pop()


        return jsonify({

            "error": (

                "DAVA could not connect "
                "to the AI model. Please "
                "make sure Ollama is running."

            )

        }), 500


    # =================================
    # SAVE DAVA RESPONSE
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

                if len(
                    user_message
                ) > 20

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

create_database()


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