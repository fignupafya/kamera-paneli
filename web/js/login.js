// Giriş sayfası. Bu sayfa ve dosyaları şifresiz açılabilen tek yerdir; dil dosyaları dışında modül yüklemez.

import { lang, languagePicker, t, translatePage } from "./i18n.js";

translatePage();
languagePicker(document.getElementById("language"));

const lock = "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3";
for (const mark of document.querySelectorAll("[data-icon=lock]")) {
  mark.innerHTML = `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${lock}"/></svg>`;
}

const form = document.getElementById("login-form");
const message = document.getElementById("login-message");

// Şifre kapalıysa ya da zaten giriş yapılmışsa doğrudan panele geç.
const status = await fetch("/api/auth/status", { headers: { "X-Lang": lang } }).then((r) => r.json()).catch(() => null);
if (status && (!status.enabled || status.authenticated)) location.replace("/");

// Şifremi unuttum: yalnızca panelin çalıştığı bilgisayarda görünür (sunucu da yalnızca oradan kabul eder)
const resetForm = document.getElementById("reset-form");
const resetMessage = document.getElementById("reset-message");
const forgot = document.getElementById("forgot");
forgot.hidden = !status?.can_reset;
forgot.addEventListener("click", () => {
  form.hidden = true;
  resetForm.hidden = false;
  document.getElementById("new-password").focus();
});
document.getElementById("back-to-login").addEventListener("click", () => {
  resetForm.hidden = true;
  form.hidden = false;
});

resetForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const first = document.getElementById("new-password").value;
  const second = document.getElementById("new-password-2").value;
  resetMessage.hidden = true;
  if (first !== second) {
    resetMessage.textContent = t("Şifreler aynı değil.");
    resetMessage.hidden = false;
    return;
  }
  const button = resetForm.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    const res = await fetch("/api/auth/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Lang": lang },
      body: JSON.stringify({ new: first }),
    });
    if (res.ok) return location.replace("/");
    const data = await res.json().catch(() => ({}));
    resetMessage.textContent = data.detail ?? t("Şifre kaydedilemedi.");
    resetMessage.hidden = false;
  } catch {
    resetMessage.textContent = t("Panele ulaşılamadı.");
    resetMessage.hidden = false;
  } finally {
    button.disabled = false;
  }
});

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
