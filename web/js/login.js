// Giriş sayfası. Bu sayfa ve dosyaları şifresiz açılabilen tek yerdir; dil dosyaları dışında modül yüklemez.

import { lang, languagePicker, t, translatePage } from "./i18n.js";

translatePage();
languagePicker(document.getElementById("language"));

const lock = "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3";
const mark = document.querySelector("[data-icon=lock]");
mark.innerHTML = `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${lock}"/></svg>`;

const form = document.getElementById("login-form");
const message = document.getElementById("login-message");

// Şifre kapalıysa ya da zaten giriş yapılmışsa doğrudan panele geç.
const status = await fetch("/api/auth/status", { headers: { "X-Lang": lang } }).then((r) => r.json()).catch(() => null);
if (status && (!status.enabled || status.authenticated)) location.replace("/");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  message.hidden = true;
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Lang": lang },
      body: JSON.stringify({
        password: document.getElementById("password").value,
        remember: document.getElementById("remember").checked,
      }),
    });
    if (res.ok) return location.replace("/");
    const data = await res.json().catch(() => ({}));
    message.textContent = data.detail ?? t("Giriş yapılamadı.");
    message.hidden = false;
    document.getElementById("password").select();
  } catch {
    message.textContent = t("Panele ulaşılamadı.");
    message.hidden = false;
  } finally {
    button.disabled = false;
  }
});
