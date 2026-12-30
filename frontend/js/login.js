const emailEl = document.getElementById("email");
const passwordEl = document.getElementById("password");
const emailError = document.getElementById("email-error");
const passwordError = document.getElementById("password-error");
const formError = document.getElementById("form-error");
const toggleBtn = document.getElementById("pw-toggle");

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// The "Demo mode" note is no longer true now that the backend is connected.
const demoNote = document.querySelector(".demo-note");
if (demoNote) demoNote.remove();

// Show / hide the password
toggleBtn.addEventListener("click", function () {
  const hidden = passwordEl.type === "password";
  passwordEl.type = hidden ? "text" : "password";
  toggleBtn.textContent = hidden ? "Hide" : "Show";
});

// Real login: asks the FastAPI backend to check the credentials.
// Resolves to { ok: true, data } or { ok: false, message }.
async function loginUser(identifier, password) {
  const r = await App.request(
    "POST",
    "/api/auth/login",
    { identifier: identifier, password: password },
    { timeout: 15000 }
  );

  if (r.failure === "timeout") {
    return { ok: false, message: "The server took too long to respond. Please try again." };
  }
  if (r.failure === "network") {
    return { ok: false, message: "Cannot reach the server. Check that the backend is running and try again." };
  }
  if (!r.ok) {
    if (r.status === 401) return { ok: false, message: "Incorrect email or password." };
    if (r.status === 422) return { ok: false, message: "Please check your email and password and try again." };
    if (r.status === 429) return { ok: false, message: "Too many attempts. Please wait a moment and try again." };
    if (r.status >= 500) return { ok: false, message: "Server error. Please try again later." };
    return { ok: false, message: App.messageFrom(r.data) || "Login failed (error " + r.status + ")." };
  }
  if (!r.data || !r.data.access_token) {
    return { ok: false, message: "Unexpected response from the server. Please try again." };
  }
  return { ok: true, data: r.data };
}

async function handleLogin() {
  const email = emailEl.value.trim();
  const password = passwordEl.value;
  let valid = true;

  emailError.textContent = "";
  passwordError.textContent = "";
  formError.textContent = "";

  if (!EMAIL_PATTERN.test(email)) {
    emailError.textContent = "Enter a valid email address.";
    valid = false;
  }
  if (password.length < 6) {
    passwordError.textContent = "Password must be at least 6 characters.";
    valid = false;
  }
  if (!valid) return;

  const button = document.getElementById("login-btn");
  if (button.disabled) return; // ignore double clicks and repeated Enter
  button.disabled = true;
  button.textContent = "Logging in...";

  let leaving = false;
  try {
    const result = await loginUser(email, password);
    if (result.ok) {
      // Stores the token and email. The password is never stored.
      App.saveSession(email, result.data);
      leaving = true;
      window.location.href = localStorage.getItem("pendingJoin")
  ? "campus.html"
  : "index.html";
    } else {
      formError.textContent = result.message;
    }
  } catch (err) {
    formError.textContent = "Something went wrong. Please try again.";
  } finally {
    if (!leaving) {
      button.disabled = false;
      button.textContent = "Log in";
    }
  }
}

document.getElementById("login-btn").addEventListener("click", handleLogin);
passwordEl.addEventListener("keydown", function (e) {
  if (e.key === "Enter") handleLogin();
});