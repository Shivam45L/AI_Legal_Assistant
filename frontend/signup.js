const signupForm = document.querySelector("#signupForm");
const authError = document.querySelector("#authError");
const submitButton = document.querySelector("#submitButton");

document.querySelectorAll("[data-password-toggle]").forEach(button => {
  button.addEventListener("click", () => {
    const input = document.getElementById(button.dataset.passwordToggle);
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", `${show ? "Hide" : "Show"} ${input.labels[0].textContent.toLowerCase()}`);
    button.setAttribute("aria-pressed", String(show));
  });
});

function clearLexaiStorage() {
  try {
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index);
      if (key && key.startsWith("lexai.")) localStorage.removeItem(key);
    }
  } catch { /* storage may be disabled */ }
}

signupForm.addEventListener("submit", async event => {
  event.preventDefault();
  authError.textContent = "";
  const password = document.querySelector("#password").value;
  const confirmPassword = document.querySelector("#confirmPassword").value;
  if (password !== confirmPassword) {
    authError.textContent = "Passwords do not match.";
    return;
  }
  submitButton.disabled = true;
  submitButton.textContent = "Creating account…";
  try {
    const response = await fetch("/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        identifier: document.querySelector("#identifier").value,
        password,
      }),
    });
    const result = await response.json();
    if (response.status === 401) clearLexaiStorage();
    if (!response.ok) throw new Error(result.detail || "Could not create your account.");
    clearLexaiStorage();
    window.location.assign("/");
  } catch (error) {
    authError.textContent = error.message || "Could not create your account. Try again.";
    submitButton.disabled = false;
    submitButton.textContent = "Create account";
  }
});
