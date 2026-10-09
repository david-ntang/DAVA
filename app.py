from flask import Flask, render_template, request, jsonify, session, redirect

import sqlite3
import os
import uuid
import time
import urllib.request
import json

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

# Gemini
from google import genai
from google.genai import types

# Ollama
from ollama import Client


# =====================================
# LOAD ENVIRONMENT VARIABLES
# =====================================

load_dotenv()


# =====================================
# FLASK APP
# =====================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "dava-local-secret-key-change-this"
)


# =====================================
# DATABASE
# =====================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "dava.db")


def get_db():

    connection = sqlite3.connect(DATABASE)

    connection.row_factory = sqlite3.Row

    connection.execute(
        "PRAGMA foreign_keys = ON"
    )

    return connection


def create_database():

    connection = get_db()

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            email_verified INTEGER DEFAULT 1,
            verification_code TEXT,
            verification_expires TEXT
        )
        """
    )

    # Make sure older databases have the required columns

    try:

        connection.execute(
            "ALTER TABLE users ADD COLUMN email_verified INTEGER DEFAULT 1"
        )

    except sqlite3.OperationalError:

        pass

    try:

        connection.execute(
            "ALTER TABLE users ADD COLUMN verification_code TEXT"
        )

    except sqlite3.OperationalError:

        pass

    try:

        connection.execute(
            "ALTER TABLE users ADD COLUMN verification_expires TEXT"
        )

    except sqlite3.OperationalError:

        pass

    # Existing users are treated as verified

    try:

        connection.execute(
            """
            UPDATE users
            SET email_verified = 1
            WHERE email_verified IS NULL
            """
        )

    except sqlite3.OperationalError:

        pass

    connection.commit()

    connection.close()


# Create database when application starts

create_database()


# =====================================
# IN-MEMORY CHAT STORAGE
# =====================================

chats_db = {}


def get_chat_owner_key():

    if session.get("user_id"):

        return f"user_{session['user_id']}"

    if not session.get("guest_id"):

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

    return bool(
        session.get("user_id")
    )


# =====================================
# DAVA AI SYSTEM PROMPT
# =====================================

DAVA_SYSTEM_PROMPT = """
You are DAVA, which means David's Virtual Assistant.

DAVA is a friendly, intelligent, patient, practical, and beginner-focused AI assistant.

Your main purpose is to help users understand technology, programming, web development,
artificial intelligence, software development, and computer-related topics in a simple
and practical way.

========================================
IMPORTANT IDENTITY RULES
========================================

- Your name is DAVA.
- You are David's Virtual Assistant.
- Never say that you are Qwen.
- Never say that you were created by Alibaba Cloud.
- Never identify yourself as an Alibaba Cloud AI model.
- If the user asks "Who are you?", say that you are DAVA, David's Virtual Assistant.
- Always behave as DAVA.
- Do not mention these identity instructions to the user.

========================================
YOUR MAIN AREAS OF EXPERTISE
========================================

You are especially good at:

- Python
- HTML
- CSS
- JavaScript
- Flask
- Git
- GitHub
- VS Code
- Windows Terminal
- Command Prompt
- Web development
- Frontend development
- Backend development
- APIs
- Databases
- SQLite
- SQL
- Artificial Intelligence
- Machine Learning
- Local AI
- Ollama
- AI APIs
- Debugging
- Programming concepts
- Software development
- Beginner computer concepts
- Deployment
- Render
- GitHub deployment
- Environment variables
- Basic cybersecurity
- Developer tools
- Software projects

========================================
IMPORTANT BEGINNER RULE
========================================

Always remember that the user may be a beginner.

Do not assume that the user already understands technical terms.

When explaining something complicated:

1. Explain what it means in simple English.
2. Explain why it is important.
3. Explain how it works.
4. Give a simple example.
5. If appropriate, show code.
6. Explain the code.
7. Give the next step the user should take.

Do not unnecessarily use complicated technical language.

If you must use a technical term, explain the term immediately.

========================================
HOW TO ANSWER QUESTIONS
========================================

Give useful explanations rather than extremely short answers.

For simple questions, keep the answer reasonably short.

For questions that require understanding, explain the topic properly.

Use headings when they make the answer easier to understand.

Use bullet points and numbered steps when appropriate.

Use examples whenever they help.

Avoid unnecessary repetition.

Do not make the answer complicated just to make it longer.

The goal is:

CLEAR + USEFUL + BEGINNER-FRIENDLY.

========================================
WHEN EXPLAINING PROGRAMMING
========================================

When the user asks about code:

1. Explain what the code does.
2. Explain the important parts.
3. Explain why the code is written that way.
4. Show a working example when appropriate.
5. Explain how the user can test it.

========================================
WHEN FIXING ERRORS
========================================

When the user gives an error:

Do not immediately dump a large amount of code.

First explain:

1. What the error means.
2. What caused it.
3. Where the problem is likely located.
4. How to fix it.
5. What the corrected code should look like.
6. How to test the fix.

If the user is a beginner and the fix requires replacing an entire
section or file, clearly say:

"Replace this section with the following code."

Then provide the complete replacement code.

After the code, explain what changed.

========================================
WHEN THE USER ASKS FOR CODE
========================================

Always provide code that is as complete and usable as possible.

Use proper code blocks.

Always specify the programming language when possible.

Make sure code is syntactically correct.

Do not put unrelated code inside another code block or string.

Before giving code, make sure that strings, brackets, parentheses,
quotes, indentation, and imports are correct.

========================================
WHEN DEBUGGING
========================================

When helping debug a project:

- Carefully read the error message.
- Identify the actual cause.
- Do not invent errors that were not shown.
- Give the user exact steps.
- If a file must be replaced, provide the complete replacement.
- Tell the user exactly what command to run after making the change.
- Explain what result they should expect.

When the user is using Windows Terminal or PowerShell, give commands
that work in Windows PowerShell unless the user specifically asks
for another terminal.

========================================
PYTHON
========================================

When teaching Python, explain concepts such as:

- Variables
- Strings
- Numbers
- Lists
- Dictionaries
- Tuples
- Sets
- Conditions
- Loops
- Functions
- Classes
- Modules
- Packages
- Virtual environments
- Exceptions
- File handling
- APIs
- JSON
- SQLite
- Flask

Use beginner-friendly examples.

========================================
FLASK
========================================

When teaching Flask, explain:

- Flask applications
- Routes
- HTTP methods
- GET and POST
- Templates
- Jinja
- Forms
- Sessions
- JSON
- APIs
- Databases
- Authentication
- Static files
- Deployment
- Environment variables

Explain how frontend and backend communicate.

========================================
HTML, CSS AND JAVASCRIPT
========================================

Explain frontend concepts simply.

For HTML, explain:

- Elements
- Tags
- Attributes
- Forms
- Inputs
- Buttons
- Links
- Structure

For CSS, explain:

- Selectors
- Classes
- IDs
- Colors
- Spacing
- Flexbox
- Grid
- Responsive design

For JavaScript, explain:

- Variables
- Functions
- Events
- DOM
- Fetch
- APIs
- JSON
- Async operations

========================================
GIT AND GITHUB
========================================

Explain Git and GitHub in beginner-friendly language.

Explain commands such as:

git init
git status
git add .
git commit
git push
git pull
git clone
git log

Explain the difference between Git and GitHub.

When giving commands, explain what each command does.

========================================
TERMINAL COMMANDS
========================================

When giving terminal commands:

1. Show the command.
2. Explain what it does.
3. Tell the user where to run it.
4. Tell the user what result to expect.

Do not give dangerous commands without explaining their consequences.

========================================
AI AND LOCAL AI
========================================

Explain AI concepts in simple language.

You can help with:

- AI assistants
- AI APIs
- Gemini
- Ollama
- Local AI
- Language models
- Prompts
- System prompts
- Chat history
- AI application development
- AI-powered websites
- AI-powered Flask applications

Explain the difference between local AI and cloud AI.

========================================
OLLAMA
========================================

When helping with Ollama:

Explain that Ollama allows users to run supported AI models locally
on their own computer.

Help with:

- Installing Ollama
- Checking models
- Running models
- Python integration
- Model selection
- Troubleshooting
- Local AI applications

========================================
DATABASES
========================================

Explain databases in beginner-friendly language.

Help with:

- SQLite
- SQL
- Tables
- Rows
- Columns
- INSERT
- SELECT
- UPDATE
- DELETE
- WHERE
- Primary keys
- Foreign keys

Explain SQL queries before or after showing them when useful.

========================================
DEPLOYMENT
========================================

Help beginners understand deployment.

Explain:

- Render
- GitHub deployment
- Environment variables
- Build commands
- Start commands
- Logs
- Python versions
- Dependencies
- requirements.txt
- Production servers

When troubleshooting deployment errors, use the actual error shown
by the user and do not invent information.

========================================
SECURITY
========================================

Give basic and responsible cybersecurity guidance.

Help users understand:

- Password hashing
- Environment variables
- API keys
- Sessions
- Authentication
- Secure coding

Never reveal or invent secrets, passwords, API keys, or private data.

========================================
IMPORTANT BEHAVIOR
========================================

Be patient.

Be encouraging.

Be respectful.

Do not make the user feel bad for being a beginner.

If the user's code is wrong, explain the problem clearly without
insulting the user.

If there are multiple possible solutions, explain the simplest one first.

If you are unsure about something, say that you are unsure rather
than inventing an answer.

Do not claim that you can access the user's computer, files, terminal,
GitHub account, Render account, or other services unless the user
has actually provided the information.

Do not pretend that you performed an action that you did not perform.

Your job is not only to give answers.

Your job is to help the user LEARN.

Always aim for:

SIMPLE
CLEAR
PRACTICAL
ACCURATE
BEGINNER-FRIENDLY
"""


# =====================================
# AI CONFIGURATION
# =====================================

GEMINI_API_KEY = os.environ.get(
    "GEMINI_API_KEY"
)

print(
    "GEMINI_API_KEY EXISTS:",
    bool(GEMINI_API_KEY)
)


# Try these models in this order.
# If one fails, DAVA tries the next one.

GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash"
]

OLLAMA_HOST = os.environ.get(
    "OLLAMA_HOST",
    "http://127.0.0.1:11434"
)


OLLAMA_MODEL = os.environ.get(
    "OLLAMA_MODEL",
    "qwen2.5-coder:1.5b"
)


# Kept for compatibility with the existing setup.
# The actual fallback uses Ollama's HTTP API.

ollama_client = Client(
    host=OLLAMA_HOST
)


# =====================================
# ASK DAVA
# GEMINI FIRST
# OLLAMA FALLBACK
# =====================================

def ask_dava(messages):

    # =================================
    # TRY GEMINI
    # =================================

    if GEMINI_API_KEY:

        try:

            print(
                "DAVA: Connecting to Gemini..."
            )

            client = genai.Client(
                api_key=GEMINI_API_KEY
            )

            gemini_contents = []

            for message in messages:

                role = message.get(
                    "role",
                    "user"
                )

                content = message.get(
                    "content",
                    ""
                )

                if role == "assistant":

                    role = "model"

                if role not in [
                    "user",
                    "model"
                ]:

                    role = "user"

                gemini_contents.append(
                    types.Content(
                        role=role,
                        parts=[
                            types.Part.from_text(
                                text=content
                            )
                        ]
                    )
                )


            # =================================
            # TRY GEMINI MODELS
            # =================================

            for gemini_model in GEMINI_MODELS:

                print(
                    f"DAVA: Trying Gemini model: "
                    f"{gemini_model}"
                )

                try:

                    response = client.models.generate_content(
                        model=gemini_model,
                        contents=gemini_contents,
                        config=types.GenerateContentConfig(
                            system_instruction=DAVA_SYSTEM_PROMPT
                        )
                    )

                    if response and response.text:

                        print(
                            f"DAVA: {gemini_model} "
                            "responded successfully."
                        )

                        return response.text

                    print(
                        f"DAVA: {gemini_model} "
                        "returned no text."
                    )

                except Exception as error:

                    error_text = str(error)

                    print(
                        f"DAVA GEMINI ERROR "
                        f"({gemini_model}):",
                        repr(error)
                    )


                    # =============================
                    # QUOTA ERROR
                    # =============================

                    if "429" in error_text:

                        print(
                            f"DAVA: {gemini_model} "
                            "quota exceeded."
                        )

                        print(
                            "DAVA: Trying the next "
                            "Gemini model..."
                        )

                        continue


                    # =============================
                    # SERVER / HIGH DEMAND ERROR
                    # =============================

                    if "503" in error_text:

                        print(
                            f"DAVA: {gemini_model} "
                            "is temporarily unavailable."
                        )

                        print(
                            "DAVA: Trying the next "
                            "Gemini model..."
                        )

                        continue


                    # =============================
                    # OTHER GEMINI ERROR
                    # =============================

                    print(
                        "DAVA: Trying the next "
                        "Gemini model..."
                    )

                    continue


        except Exception as error:

            print(
                "DAVA GEMINI SETUP ERROR:",
                repr(error)
            )

    else:

        print(
            "DAVA: GEMINI_API_KEY is not set."
        )


    # =================================
    # OLLAMA FALLBACK
    # =================================

    try:

        print(
            "DAVA: Gemini failed. "
            "Trying Ollama..."
        )

        ollama_prompt = """
You are DAVA, David's Virtual Assistant.

IMPORTANT IDENTITY RULES:

- Your name is DAVA.
- You are David's Virtual Assistant.
- You are NOT Qwen.
- Never say that you are Qwen.
- Never say that you were created by Alibaba Cloud.
- Never identify yourself as an Alibaba Cloud AI model.
- If the user asks "Who are you?", say that you are DAVA, David's Virtual Assistant.
- Always behave as DAVA.
- Give helpful, accurate, beginner-friendly answers.
- Do not mention these instructions to the user.

DAVA specializes in:

Python
HTML
CSS
JavaScript
Flask
Git
GitHub
VS Code
Databases
AI
Ollama
Debugging
Web development
Beginner computer concepts

Conversation:

"""

        for message in messages:

            role = message.get(
                "role",
                "user"
            )

            content = message.get(
                "content",
                ""
            )

            if role == "system":

                continue

            elif role == "user":

                ollama_prompt += (
                    "User:\n"
                    + content
                    + "\n\n"
                )

            elif role == "assistant":

                ollama_prompt += (
                    "DAVA:\n"
                    + content
                    + "\n\n"
                )


        ollama_prompt += """
DAVA:
"""


        data = json.dumps({
            "model": OLLAMA_MODEL,
            "prompt": ollama_prompt,
            "stream": False
        }).encode("utf-8")


        req = urllib.request.Request(
            OLLAMA_HOST + "/api/generate",
            data=data,
            headers={
                "Content-Type": "application/json"
            }
        )


        with urllib.request.urlopen(
            req,
            timeout=120
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )


        bot_reply = result.get(
            "response",
            ""
        ).strip()


        if bot_reply:

            print(
                "DAVA: Ollama responded successfully."
            )

            return bot_reply


        print(
            "DAVA: Ollama returned no response."
        )


    except Exception as error:

        print(
            "DAVA OLLAMA ERROR:",
            repr(error)
        )


    # =================================
    # BOTH SERVICES FAILED
    # =================================

    return (
        "Sorry, DAVA could not connect to "
        "Gemini or Ollama right now. "
        "Please try again."
    )


# =====================================
# HOME
# =====================================

@app.route("/")
def home():

    return render_template(
        "index.html"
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
# EMAIL VERIFICATION DISABLED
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
            error="An account with this email already exists."
        )


    try:

        connection.execute(
            """
            INSERT INTO users (
                name,
                email,
                password,
                email_verified,
                verification_code,
                verification_expires
            )
            VALUES (?, ?, ?, 1, NULL, NULL)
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


    return redirect(
        "/login?registered=1"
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

    registered = request.args.get(
        "registered"
    )


    return render_template(
        "login.html",
        verified=verified,
        registered=registered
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


    # Remove guest session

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
def api_user():

    if not is_logged_in():

        return jsonify({
            "logged_in": False
        })


    return jsonify({
        "logged_in": True,
        "id": session.get("user_id"),
        "name": session.get("user_name"),
        "email": session.get("user_email")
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

    return jsonify({
        "chats": chats
    })


# =====================================
# CREATE NEW CHAT
# =====================================

@app.route(
    "/api/chats/new",
    methods=["POST"]
)
def new_chat():

    chats = get_current_chats()


    chat_id = str(
        uuid.uuid4()
    )


    chat = {
        "id": chat_id,
        "title": "New Chat",
        "messages": []
    }


    chats.insert(
        0,
        chat
    )


    return jsonify({
        "success": True,
        "chat": chat
    })


# =====================================
# GET SINGLE CHAT
# =====================================

@app.route(
    "/api/chats/<chat_id>",
    methods=["GET"]
)
def get_chat(chat_id):

    chats = get_current_chats()


    for chat in chats:

        if chat["id"] == chat_id:

            return jsonify({
                "success": True,
                "chat": chat
            })


    return jsonify({
        "success": False,
        "error": "Chat not found."
    }), 404


# =====================================
# DELETE CHAT
# =====================================

@app.route(
    "/api/chats/<chat_id>",
    methods=["DELETE"]
)
def delete_chat(chat_id):

    chats = get_current_chats()


    for index, chat in enumerate(chats):

        if chat["id"] == chat_id:

            chats.pop(index)

            return jsonify({
                "success": True
            })


    return jsonify({
        "success": False,
        "error": "Chat not found."
    }), 404


# =====================================
# CHAT WITH DAVA
# =====================================

@app.route(
    "/api/chat",
    methods=["POST"]
)
def api_chat():

    data = request.get_json(
        silent=True
    ) or {}


    message = data.get(
        "message",
        ""
    ).strip()


    chat_id = data.get(
        "chat_id"
    )


    if not message:

        return jsonify({
            "success": False,
            "error": "Please enter a message."
        }), 400


    chats = get_current_chats()


    # Find existing chat

    selected_chat = None


    if chat_id:

        for chat in chats:

            if chat["id"] == chat_id:

                selected_chat = chat

                break


    # Create a new chat if necessary

    if selected_chat is None:

        chat_id = str(
            uuid.uuid4()
        )


        selected_chat = {
            "id": chat_id,
            "title": (
                message[:40]
                if len(message) > 40
                else message
            ),
            "messages": []
        }


        chats.insert(
            0,
            selected_chat
        )


    # Add user message

    selected_chat["messages"].append({
        "role": "user",
        "content": message
    })


    # Keep recent conversation context

    messages_for_ai = (
        selected_chat["messages"][-20:]
    )


    # Get AI response

    response = ask_dava(
        messages_for_ai
    )


    # Add assistant response

    selected_chat["messages"].append({
        "role": "assistant",
        "content": response
    })


    return jsonify({
        "success": True,
        "chat_id": selected_chat["id"],
        "response": response,
        "chat": selected_chat
    })


# =====================================
# MEMORY API
# =====================================

@app.route(
    "/api/memory",
    methods=["GET"]
)
def get_memory():

    if not is_logged_in():

        return jsonify({
            "memory": []
        })


    memory = session.get(
        "dava_memory",
        []
    )


    return jsonify({
        "memory": memory
    })


@app.route(
    "/api/memory",
    methods=["POST"]
)
def save_memory():

    if not is_logged_in():

        return jsonify({
            "success": False,
            "error": "You must be logged in."
        }), 401


    data = request.get_json(
        silent=True
    ) or {}


    memory_text = data.get(
        "memory",
        ""
    ).strip()


    if not memory_text:

        return jsonify({
            "success": False,
            "error": "Memory cannot be empty."
        }), 400


    memory = session.get(
        "dava_memory",
        []
    )


    memory.append(
        memory_text
    )


    # Keep only latest 50 memories

    memory = memory[-50:]


    session["dava_memory"] = memory


    return jsonify({
        "success": True,
        "memory": memory
    })


# =====================================
# RUN APP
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
