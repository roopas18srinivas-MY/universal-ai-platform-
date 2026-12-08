// IDs match chatbot.html exactly (browser ID lookups are case-sensitive).
const chatMessages = document.getElementById("messages");
const userInput = document.getElementById("user-input");
const sendButton = document.getElementById("send-btn");

const MAX_MESSAGE_LENGTH = 8000; // backend limit
const CHAT_TIMEOUT_MS = 75000;   // the backend allows Gemini up to 60 seconds

let conversationId = null; // kept in memory while this page is open
let sending = false;

userInput.maxLength = MAX_MESSAGE_LENGTH;

// Create and display a message bubble.
// "sources" is shown only if the backend actually sends some.
function addMessage(message, sender, sources = "") {
  const messageDiv = document.createElement("div");
  messageDiv.classList.add("msg", sender);

  const messageText = document.createElement("div");
  messageText.textContent = message;
  messageDiv.appendChild(messageText);

  if (sources) {
    const sourceText = document.createElement("small");
    sourceText.classList.add("sources");
    sourceText.textContent = "Sources: " + sources;
    messageDiv.appendChild(sourceText);
  }

  chatMessages.appendChild(messageDiv);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return messageDiv;
}

// Error with a status code, so sendMessage can react to 401 specially.
class ChatError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Turns a failed App.request result into a ChatError with a friendly message.
function toChatError(r) {
  if (r.failure === "timeout") return new ChatError("The AI took too long to respond. Please try again.", 504);
  if (r.failure === "network") return new ChatError("Cannot reach the server. Check that the backend is running.", 0);
  if (r.status === 401) return new ChatError("Session expired.", 401);
  if (r.status === 404) return new ChatError("Conversation not found. Please send your message again.", 404);
  if (r.status === 422) return new ChatError("Your message could not be processed. Try a shorter message.", 422);
  if (r.status === 503) return new ChatError(App.messageFrom(r.data) || "The AI service is unavailable or not configured.", 503);
  if (r.status === 502 || r.status === 504) {
    return new ChatError(App.messageFrom(r.data) || "The AI did not respond. Please try again.", r.status);
  }
  return new ChatError(App.messageFrom(r.data) || "Request failed (error " + r.status + ").", r.status);
}

async function ensureConversation() {
  if (conversationId !== null) return conversationId;
  const r = await App.request("POST", "/api/chatbot/conversations", { title: "New conversation" }, { auth: true });
  if (!r.ok) throw toChatError(r);
  conversationId = r.data.id;
  return conversationId;
}

async function getBotReply(userMessage) {
  const id = await ensureConversation();
  const r = await App.request(
    "POST",
    "/api/chatbot/conversations/" + id + "/chat",
    { content: userMessage },
    { auth: true, timeout: CHAT_TIMEOUT_MS }
  );
  if (!r.ok) {
    if (r.status === 404) conversationId = null; // start a new one next time
    throw toChatError(r);
  }
  const reply = r.data && r.data.assistant_message && r.data.assistant_message.content;
  if (!reply) throw new ChatError("The AI returned an empty reply. Please try again.", 502);
  return reply;
}

// Send message
async function sendMessage() {
  if (sending) return;

  const message = userInput.value.trim();
  if (!message) return;
  if (message.length > MAX_MESSAGE_LENGTH) {
    addMessage("Your message is too long (maximum " + MAX_MESSAGE_LENGTH + " characters).", "bot");
    return;
  }

  sending = true;
  sendButton.disabled = true;

  // The user's message stays visible whatever happens next.
  addMessage(message, "user");
  userInput.value = "";

  const thinkingMessage = addMessage("Thinking...", "thinking");

  try {
    const reply = await getBotReply(message);
    thinkingMessage.remove();
    addMessage(reply, "bot"); // the real AI reply; no sources until RAG exists
  } catch (error) {
    thinkingMessage.remove();
    if (error instanceof ChatError && error.status === 401) {
      App.goToLogin();
      return;
    }
    addMessage(
      error instanceof ChatError ? error.message : "Sorry, something went wrong. Please try again.",
      "bot"
    );
    console.error(error instanceof ChatError ? "Chat error, status " + error.status : "Unexpected chat error");
  } finally {
    sending = false;
    sendButton.disabled = false;
    userInput.focus();
  }
}

sendButton.addEventListener("click", sendMessage);

userInput.addEventListener("keydown", function (event) {
  if (event.key === "Enter") {
    sendMessage();
  }
});