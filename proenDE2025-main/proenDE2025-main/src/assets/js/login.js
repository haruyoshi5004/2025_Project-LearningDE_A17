// entirely writtern with GPT-5.1-Codex 2025-12-7

document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("form[action='/api/users/login']");
  const errorDiv = document.getElementById("login-error");
  if (!form) return;

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (errorDiv) errorDiv.textContent = "";


    // Use FormData for robust field collection, then convert to URLSearchParams for fetch
    const formDataObj = new FormData(form);
    const formData = new URLSearchParams();
    for (const [key, value] of formDataObj.entries()) {
      formData.append(key, value);
    }

    try {
      const resp = await fetch(form.action, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: formData.toString(),
        credentials: "include", // ensure cookies are sent/accepted
      });

      if (!resp.ok) {
        let msg = `Login failed: ${resp.status}`;
        try {
          const j = await resp.json();
          if (j.detail) msg = j.detail;
          else if (j.message) msg = j.message;
        } catch (e) {
          // ignore
        }
        if (errorDiv) errorDiv.textContent = msg;
        return;
      }

      // success: server sets cookie; optionally process JSON body
      try {
        const j = await resp.json();
        // if the API returns where to go next, follow it
        if (j.next) {
          window.location.href = j.next;
          return;
        }
      } catch (e) {
        // ignore json parse errors
      }

      // default redirect to root
      window.location.href = "/";
    } catch (err) {
      if (errorDiv) errorDiv.textContent = "Network error during login";
    }
  });
});
