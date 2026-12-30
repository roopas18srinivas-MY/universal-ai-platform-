const nameEl = document.getElementById("name");
const emailEl = document.getElementById("email");
const passwordEl = document.getElementById("password");
const confirmEl = document.getElementById("confirm");
const toggleBtn = document.getElementById("pw-toggle");
const fillEl = document.getElementById("strength-fill");
const strengthText = document.getElementById("strength-text");
const formError = document.getElementById("form-error");

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// The "Demo mode" note is no longer true now that the backend is connected.
const demoNote = document.querySelector(".demo-note");
if (demoNote) demoNote.remove();

function setError(id, text) {
  document.getElementById(id).textContent = text;
}

// Score the password from 0 to 4
function passwordScore(pw) {
  let score = 0;
  if (pw.length >= 8) score++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
  if (/\d/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  return score;
}

passwordEl.addEventListener("input", function () {
  const pw = passwordEl.value;
  const score = passwordScore(pw);
  const levels = [
    { text: "Use at least 8 characters.", color: "#dc2626" },
    { text: "Weak", color: "#dc2626" },
    { text: "Fair", color: "#f59e0b" },
    { text: "Good", color: "#10b981" },
    { text: "Strong", color: "#059669" }
  ];
  const level = pw === "" ? levels[0] : levels[score];
  fillEl.style.width = (pw === "" ? 0 : Math.max(score, 1) * 25) + "%";
  fillEl.style.background = level.color;
  strengthText.textContent = level.text;
});

toggleBtn.addEventListener("click", function () {
  const hidden = passwordEl.type === "password";
  passwordEl.type = hidden ? "text" : "password";
  confirmEl.type = hidden ? "text" : "password";
  toggleBtn.textContent = hidden ? "Hide" : "Show";
});

// The backend requires a username (3-50 characters: letters, digits, _ . -).
// The form has no username field, so one is built from the email.
function makeUsername(email) {
  let base = email.split("@")[0].replace(/[^A-Za-z0-9_.-]/g, "").slice(0, 40);
  while (base.length < 3) base += "_";
  return base + "_" + Math.random().toString(36).slice(2, 6);
}

function networkMessage(r) {
  if (r.failure === "timeout") return "The server took too long to respond. Please try again.";
  return "Cannot reach the server. Check that the backend is running and try again.";
}

// Real registration: create the account, then log in to get a token.
async function registerUser(email, password) {
  const signup = await App.request(
    "POST",
    "/api/auth/signup",
    { email: email, username: makeUsername(email), password: password },
    { timeout: 20000 }
  );

  if (signup.failure) return { ok: false, message: networkMessage(signup) };
  if (!signup.ok) {
    if (signup.status === 409) {
      return { ok: false, message: App.messageFrom(signup.data) || "This email is already registered." };
    }
    if (signup.status === 422) {
      return { ok: false, message: "Please check your details. The password needs 8+ characters with a letter and a number." };
    }
    if (signup.status >= 500) return { ok: false, message: "Server error. Please try again later." };
    return { ok: false, message: App.messageFrom(signup.data) || "Could not create the account (error " + signup.status + ")." };
  }

  // The account exists. Log in so the user arrives with a token.
  const login = await App.request("POST", "/api/auth/login", { identifier: email, password: password });
  if (!login.ok || !login.data || !login.data.access_token) {
    return { ok: true, loggedIn: false };
  }
  return { ok: true, loggedIn: true, tokenData: login.data };
}

async function handleRegister() {
  const name = nameEl.value.trim();
  const email = emailEl.value.trim();
  const password = passwordEl.value;
  const confirm = confirmEl.value;
  let valid = true;

  ["name-error", "email-error", "password-error", "confirm-error"].forEach(function (id) {
    setError(id, "");
  });
  formError.textContent = "";

  if (name.length < 2) { setError("name-error", "Enter your full name."); valid = false; }
  if (!EMAIL_PATTERN.test(email)) { setError("email-error", "Enter a valid email address."); valid = false; }
  // Backend rule: 8-128 characters with at least one letter and one digit.
  if (
    passwordScore(password) < 2 || password.length < 8 || password.length > 128 ||
    !/[A-Za-z]/.test(password) || !/\d/.test(password)
  ) {
    setError("password-error", "Use 8+ characters with letters and numbers.");
    valid = false;
  }
  if (password !== confirm) { setError("confirm-error", "Passwords do not match."); valid = false; }
  if (!valid) return;

  const button = document.getElementById("register-btn");
  if (button.disabled) return; // ignore double clicks and repeated Enter
  button.disabled = true;
  button.textContent = "Creating account...";

  let leaving = false;
  try {
    const result = await registerUser(email, password);
    if (!result.ok) {
      formError.textContent = result.message;
    } else {
      // The name is kept in the browser for the top bar. The password is never stored.
      localStorage.setItem("profile", JSON.stringify({ name: name, email: email }));
      leaving = true;
      if (result.loggedIn) {
    App.saveSession(email, result.tokenData);
    window.location.href = localStorage.getItem("pendingJoin")
        ? "campus.html"
        : "index.html";
} else {
    App.clearSession();
    window.location.href = "login.html";
}
    }
  } catch (err) {
    formError.textContent = "Something went wrong. Please try again.";
  } finally {
    if (!leaving) {
      button.disabled = false;
      button.textContent = "Create account";
    }
  }
}

document.getElementById("register-btn").addEventListener("click", handleRegister);
confirmEl.addEventListener("keydown", function (e) {
  if (e.key === "Enter") handleRegister();
});