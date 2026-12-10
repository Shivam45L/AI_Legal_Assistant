const signupForm = document.querySelector("#signupForm");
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
  }
});
