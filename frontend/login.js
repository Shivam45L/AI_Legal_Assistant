const loginForm = document.querySelector("#loginForm");
const authError = document.querySelector("#authError");
const submitButton = document.querySelector("#submitButton");

function clearLexaiStorage() {
  try {
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index);
      if (key && key.startsWith("lexai.")) localStorage.removeItem(key);
    }
  } catch { /* storage may be disabled */ }
}

loginForm.addEventListener("submit", async event => {
  event.preventDefault();
  authError.textContent = "";
  submitButton.disabled = true;
  try {
    const response = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        identifier: document.querySelector("#identifier").value,
        password: document.querySelector("#password").value,
      }),
    });
    const result = await response.json();
    if (response.status === 401) clearLexaiStorage();
    if (!response.ok) throw new Error(result.detail || "Could not log in.");
    clearLexaiStorage();
    window.location.assign("/");
  } catch (error) {
    authError.textContent = error.message || "Could not log in. Try again.";
    submitButton.disabled = false;
  }
});
