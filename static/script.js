// =====================================
// DAVA JAVASCRIPT
// =====================================


// =====================================
// ELEMENTS
// =====================================

const input = document.querySelector("#messageInput");
const sendButton = document.querySelector("#sendButton");
const micButton = document.querySelector("#micButton");
const memoryButton = document.querySelector("#memoryButton");
const settingsButton = document.querySelector("#settingsButton");
const clearChat = document.querySelector("#clearChat");
const newChatButton = document.querySelector("#newChat");
const chatBox = document.querySelector("#chatBox");
const chatSearch = document.querySelector("#chatSearch");

const settingsPanel = document.querySelector("#settingsPanel");
const closeSettings = document.querySelector("#closeSettings");
const themeButton = document.querySelector("#themeButton");

const menuToggle = document.querySelector("#menuToggle");
const sidebar = document.querySelector("#sidebar");
const sidebarOverlay = document.querySelector("#sidebarOverlay");


// =====================================
// CURRENT CHAT
// =====================================

let currentChatId =
    localStorage.getItem("davaCurrentChatId");


// =====================================
// MOBILE SIDEBAR
// =====================================

function openSidebar() {

    if (sidebar) {
        sidebar.classList.add("open");
    }

    if (sidebarOverlay) {
        sidebarOverlay.classList.add("active");
    }
}


function closeSidebar() {

    if (sidebar) {
        sidebar.classList.remove("open");
    }

    if (sidebarOverlay) {
        sidebarOverlay.classList.remove("active");
    }
}


if (menuToggle) {

    menuToggle.addEventListener(
        "click",
        function (event) {

            event.preventDefault();

            event.stopPropagation();

            if (
                sidebar &&
                sidebar.classList.contains("open")
            ) {

                closeSidebar();

            } else {

                openSidebar();

            }

        }
    );

}


if (sidebarOverlay) {

    sidebarOverlay.addEventListener(
        "click",
        closeSidebar
    );

}


// =====================================
// ADD MESSAGE
// =====================================

function addMessage(sender, text) {

    const message =
        document.createElement("div");

    message.classList.add("message");


    if (sender === "You") {

        message.classList.add(
            "user-message"
        );

    } else {

        message.classList.add(
            "dava-message"
        );

    }


    let formattedText =
        escapeHtml(text || "");


    if (
        sender !== "You" &&
        typeof marked !== "undefined"
    ) {

        formattedText =
            marked.parse(text || "");

    }


    message.innerHTML = `

        <div class="avatar">

            ${sender === "You" ? "Y" : "D"}

        </div>


        <div class="message-content">

            <strong>${sender}</strong>

            <div class="markdown-content">

                ${formattedText}

            </div>

        </div>

    `;


    chatBox.appendChild(message);


    if (typeof hljs !== "undefined") {

        message
            .querySelectorAll("pre code")
            .forEach(function (block) {

                hljs.highlightElement(block);

            });

    }


    chatBox.scrollTop =
        chatBox.scrollHeight;
}


// =====================================
// TYPING
// =====================================

function showTyping() {

    removeTyping();


    const typing =
        document.createElement("div");


    typing.id =
        "typingIndicator";


    typing.classList.add(
        "message",
        "dava-message"
    );


    typing.innerHTML = `

        <div class="avatar">
            D
        </div>

        <div class="message-content">

            <strong>DAVA</strong>

            <div class="typing">
                DAVA is typing...
            </div>

        </div>

    `;


    chatBox.appendChild(typing);


    chatBox.scrollTop =
        chatBox.scrollHeight;
}


// =====================================
// REMOVE TYPING
// =====================================

function removeTyping() {

    const typing =
        document.querySelector(
            "#typingIndicator"
        );


    if (typing) {
        typing.remove();
    }
}


// =====================================
// SEND MESSAGE
// =====================================

async function sendMessage() {

    const message =
        input.value.trim();


    if (!message) {
        return;
    }


    // Create a new chat if needed

    if (!currentChatId) {

        try {

            const response =
                await fetch(
                    "/new-chat",
                    {
                        method: "POST"
                    }
                );


            const data =
                await response.json();


            currentChatId =
                data.id;


            localStorage.setItem(
                "davaCurrentChatId",
                currentChatId
            );


        } catch (error) {

            console.error(
                "NEW CHAT ERROR:",
                error
            );

            return;
        }
    }


    // Show user message

    addMessage(
        "You",
        message
    );


    input.value = "";


    showTyping();


    sendButton.disabled = true;


    try {

        const response =
            await fetch(
                "/chat",
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({

                        message:
                            message,

                        chat_id:
                            currentChatId

                    })
                }
            );


        const data =
            await response.json();


        removeTyping();


        if (!response.ok) {

            addMessage(
                "DAVA",
                data.response ||
                "Something went wrong."
            );

            return;
        }


        if (data.chat_id) {

            currentChatId =
                data.chat_id;


            localStorage.setItem(
                "davaCurrentChatId",
                currentChatId
            );

        }


        if (data.response) {

            addMessage(
                "DAVA",
                data.response
            );

        } else {

            addMessage(
                "DAVA",
                "I did not receive a response."
            );

        }


        await loadChats();

        highlightCurrentChat();


    } catch (error) {

        removeTyping();


        console.error(
            "SEND ERROR:",
            error
        );


        addMessage(
            "DAVA",
            "Sorry, I could not connect to DAVA."
        );


    } finally {

        sendButton.disabled =
            false;

        input.focus();

    }
}


// =====================================
// SEND BUTTON
// =====================================

if (sendButton) {

    sendButton.addEventListener(
        "click",
        sendMessage
    );

}


// =====================================
// ENTER KEY
// =====================================

if (input) {

    input.addEventListener(
        "keydown",
        function (event) {

            if (event.key === "Enter") {

                event.preventDefault();

                sendMessage();

            }

        }
    );

}


// =====================================
// NEW CHAT
// =====================================

if (newChatButton) {

    newChatButton.addEventListener(
        "click",
        async function () {

            try {

                const response =
                    await fetch(
                        "/new-chat",
                        {
                            method: "POST"
                        }
                    );


                const data =
                    await response.json();


                currentChatId =
                    data.id;


                localStorage.setItem(
                    "davaCurrentChatId",
                    currentChatId
                );


                chatBox.innerHTML =
                    "";


                addMessage(
                    "DAVA",
                    "Hello! 👋\n\nI'm ready for a new conversation. How can I help you?"
                );


                await loadChats();


                highlightCurrentChat();


                input.focus();


                closeSidebar();


            } catch (error) {

                console.error(
                    "NEW CHAT ERROR:",
                    error
                );

            }

        }
    );

}


// =====================================
// LOAD CHATS
// =====================================

async function loadChats() {

    try {

        const response =
            await fetch("/chats");


        const data =
            await response.json();


        const chatList =
            document.querySelector(
                "#chatList"
            );


        if (!chatList) {
            return;
        }


        chatList.innerHTML =
            "";


        if (
            !data.chats ||
            data.chats.length === 0
        ) {

            chatList.innerHTML = `

                <div class="no-history">
                    No chat history yet.
                </div>

            `;

            return;
        }


        data.chats.forEach(
            function (chat) {

                const chatItem =
                    document.createElement(
                        "div"
                    );


                chatItem.classList.add(
                    "chat-item"
                );


                chatItem.dataset.chatId =
                    chat.id;


                if (
                    String(chat.id) ===
                    String(currentChatId)
                ) {

                    chatItem.classList.add(
                        "active"
                    );

                }


                chatItem.innerHTML = `

                    <span class="chat-title">

                        💬
                        ${escapeHtml(
                            chat.title ||
                            "New Chat"
                        )}

                    </span>


                    <button
                        class="delete-chat"
                        title="Delete chat"
                    >
                        🗑️
                    </button>

                `;


                // DELETE CHAT

                const deleteButton =
                    chatItem.querySelector(
                        ".delete-chat"
                    );


                deleteButton.addEventListener(
                    "click",
                    async function (event) {

                        event.stopPropagation();


                        const confirmed =
                            confirm(
                                "Delete this chat?"
                            );


                        if (!confirmed) {
                            return;
                        }


                        try {

                            const response =
                                await fetch(
                                    "/delete-chat",
                                    {
                                        method: "POST",

                                        headers: {
                                            "Content-Type":
                                                "application/json"
                                        },

                                        body:
                                            JSON.stringify({
                                                chat_id:
                                                    chat.id
                                            })
                                    }
                                );


                            const result =
                                await response.json();


                            if (!result.success) {

                                alert(
                                    result.message ||
                                    "Could not delete chat."
                                );

                                return;
                            }


                            if (
                                String(chat.id) ===
                                String(currentChatId)
                            ) {

                                currentChatId =
                                    null;


                                localStorage.removeItem(
                                    "davaCurrentChatId"
                                );


                                chatBox.innerHTML =
                                    "";


                                addMessage(
                                    "DAVA",
                                    "Chat deleted. Start a new conversation whenever you're ready. 👋"
                                );

                            }


                            await loadChats();


                        } catch (error) {

                            console.error(
                                "DELETE ERROR:",
                                error
                            );

                        }

                    }
                );


                // OPEN CHAT

                chatItem.addEventListener(
                    "click",
                    function () {

                        openChat(chat.id);

                        closeSidebar();

                    }
                );


                chatList.appendChild(
                    chatItem
                );

            }
        );


    } catch (error) {

        console.error(
            "LOAD CHATS ERROR:",
            error
        );

    }
}


// =====================================
// OPEN CHAT
// =====================================

async function openChat(chatId) {

    try {

        const response =
            await fetch(
                "/chat/" +
                encodeURIComponent(chatId)
            );


        if (!response.ok) {

            throw new Error(
                "Chat could not be opened."
            );

        }


        const data =
            await response.json();


        currentChatId =
            data.id;


        localStorage.setItem(
            "davaCurrentChatId",
            currentChatId
        );


        chatBox.innerHTML =
            "";


        if (data.messages) {

            data.messages.forEach(
                function (message) {

                    if (
                        message.role ===
                        "user"
                    ) {

                        addMessage(
                            "You",
                            message.content
                        );

                    }


                    if (
                        message.role ===
                        "assistant"
                    ) {

                        addMessage(
                            "DAVA",
                            message.content
                        );

                    }

                }
            );

        }


        highlightCurrentChat();


        input.focus();


    } catch (error) {

        console.error(
            "OPEN CHAT ERROR:",
            error
        );

    }
}


// =====================================
// HIGHLIGHT CURRENT CHAT
// =====================================

function highlightCurrentChat() {

    document
        .querySelectorAll(".chat-item")
        .forEach(
            function (item) {

                item.classList.remove(
                    "active"
                );


                if (
                    String(
                        item.dataset.chatId
                    ) ===
                    String(currentChatId)
                ) {

                    item.classList.add(
                        "active"
                    );

                }

            }
        );
}


// =====================================
// CLEAR CHAT
// =====================================

if (clearChat) {

    clearChat.addEventListener(
        "click",
        async function () {

            if (!currentChatId) {

                chatBox.innerHTML =
                    "";

                addMessage(
                    "DAVA",
                    "There is no active chat to clear."
                );

                return;
            }


            try {

                const response =
                    await fetch(
                        "/clear-chat",
                        {
                            method: "POST",

                            headers: {
                                "Content-Type":
                                    "application/json"
                            },

                            body:
                                JSON.stringify({
                                    chat_id:
                                        currentChatId
                                })
                        }
                    );


                if (!response.ok) {

                    throw new Error(
                        "Could not clear chat."
                    );

                }


                chatBox.innerHTML =
                    "";


                addMessage(
                    "DAVA",
                    "Conversation cleared. 🧹"
                );


                await loadChats();


            } catch (error) {

                console.error(
                    "CLEAR ERROR:",
                    error
                );

            }

        }
    );

}


// =====================================
// MEMORY
// =====================================

if (memoryButton) {

    memoryButton.addEventListener(
        "click",
        async function () {

            try {

                const response =
                    await fetch(
                        "/chat",
                        {
                            method: "POST",

                            headers: {
                                "Content-Type":
                                    "application/json"
                            },

                            body:
                                JSON.stringify({

                                    message:
                                        "/memory",

                                    chat_id:
                                        currentChatId

                                })
                        }
                    );


                const data =
                    await response.json();


                addMessage(
                    "DAVA",
                    data.response ||
                    "No memory information available."
                );


            } catch (error) {

                console.error(
                    "MEMORY ERROR:",
                    error
                );

            }

        }
    );

}


// =====================================
// SETTINGS
// =====================================

if (settingsButton) {

    settingsButton.addEventListener(
        "click",
        function () {

            settingsPanel.classList.add(
                "open"
            );

            closeSidebar();

        }
    );

}


if (closeSettings) {

    closeSettings.addEventListener(
        "click",
        function () {

            settingsPanel.classList.remove(
                "open"
            );

        }
    );

}


// =====================================
// DARK MODE
// =====================================

if (themeButton) {

    themeButton.addEventListener(
        "click",
        function () {

            document.body.classList.toggle(
                "dark-mode"
            );


            if (
                document.body.classList.contains(
                    "dark-mode"
                )
            ) {

                localStorage.setItem(
                    "davaTheme",
                    "dark"
                );

            } else {

                localStorage.setItem(
                    "davaTheme",
                    "light"
                );

            }

        }
    );

}


// =====================================
// LOAD SAVED THEME
// =====================================

const savedTheme =
    localStorage.getItem(
        "davaTheme"
    );


if (savedTheme === "dark") {

    document.body.classList.add(
        "dark-mode"
    );

}


// =====================================
// MICROPHONE
// =====================================

let recognition = null;


if (
    "SpeechRecognition" in window ||
    "webkitSpeechRecognition" in window
) {

    const SpeechRecognition =
        window.SpeechRecognition ||
        window.webkitSpeechRecognition;


    recognition =
        new SpeechRecognition();


    recognition.continuous =
        false;


    recognition.interimResults =
        false;


    recognition.lang =
        "en-US";


    recognition.onstart =
        function () {

            micButton.classList.add(
                "listening"
            );

        };


    recognition.onend =
        function () {

            micButton.classList.remove(
                "listening"
            );

        };


    recognition.onresult =
        function (event) {

            const transcript =
                event.results[0][0]
                    .transcript;


            input.value =
                transcript;


            input.focus();

        };


    recognition.onerror =
        function (event) {

            console.error(
                "Speech error:",
                event.error
            );

        };


    micButton.addEventListener(
        "click",
        function () {

            try {

                if (
                    micButton.classList.contains(
                        "listening"
                    )
                ) {

                    recognition.stop();

                } else {

                    recognition.start();

                }

            } catch (error) {

                console.error(
                    "MIC ERROR:",
                    error
                );

            }

        }
    );

} else {

    if (micButton) {
        micButton.style.display = "none";
    }

}


// =====================================
// SEARCH CHAT HISTORY
// =====================================

if (chatSearch) {

    chatSearch.addEventListener(
        "input",
        async function () {

            const searchText =
                chatSearch.value
                    .toLowerCase()
                    .trim();


            const chatItems =
                document.querySelectorAll(
                    ".chat-item"
                );


            const noChats =
                document.querySelector(
                    "#noChatsMessage"
                );


            if (noChats) {
                noChats.remove();
            }


            if (!searchText) {

                chatItems.forEach(
                    function (item) {

                        item.style.display =
                            "flex";

                    }
                );

                return;
            }


            let found = 0;


            for (
                const item of chatItems
            ) {

                const chatId =
                    item.dataset.chatId;


                try {

                    const response =
                        await fetch(
                            "/chat/" +
                            encodeURIComponent(
                                chatId
                            )
                        );


                    if (!response.ok) {

                        item.style.display =
                            "none";

                        continue;
                    }


                    const chat =
                        await response.json();


                    const title =
                        (
                            chat.title ||
                            ""
                        ).toLowerCase();


                    const messages =
                        (
                            chat.messages ||
                            []
                        )
                        .map(
                            function (message) {

                                return (
                                    message.content ||
                                    ""
                                );

                            }
                        )
                        .join(" ")
                        .toLowerCase();


                    if (
                        title.includes(
                            searchText
                        ) ||
                        messages.includes(
                            searchText
                        )
                    ) {

                        item.style.display =
                            "flex";

                        found++;

                    } else {

                        item.style.display =
                            "none";

                    }


                } catch (error) {

                    item.style.display =
                        "none";

                }

            }


            if (found === 0) {

                const message =
                    document.createElement(
                        "div"
                    );


                message.id =
                    "noChatsMessage";


                message.className =
                    "no-history";


                message.textContent =
                    "No chats found.";


                document
                    .querySelector("#chatList")
                    .appendChild(message);

            }

        }
    );

}


// =====================================
// ESCAPE HTML
// =====================================

function escapeHtml(text) {

    const div =
        document.createElement(
            "div"
        );


    div.textContent =
        text;


    return div.innerHTML;
}


// =====================================
// START DAVA
// =====================================

async function startDava() {

    await loadChats();


    if (currentChatId) {

        await openChat(
            currentChatId
        );

    }


    if (input) {
        input.focus();
    }

}


startDava();