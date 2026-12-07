// Ayarlar penceresi: panel şifresi, ev ağından erişim ve port, otomatik başlatma.
// Değişiklikleri sunucu yapar (.env'e yazar, gerekirse kendini yeniden başlatır); bat dosyası gerekmez.

import { api } from "./api.js";
import { lang, t } from "./i18n.js";
import { $, busy, el, toast } from "./ui.js";

const dialog = $("#settings");
const body = $("#settings-body");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function openSettings() {
  body.replaceChildren(el("p", { class: "muted" }, t("Yükleniyor…")));
  dialog.showModal();
  await render();
}

async function render() {
  let s;
  try {
    s = await api.settings();
  } catch (error) {
    body.replaceChildren(el("p", { class: "message fail" }, error.message));
    return;
  }
  if (!s.can_edit) {
    body.replaceChildren(el("p", { class: "message fail" },
      t("Panel şifresi yokken ayarlar yalnızca panelin çalıştığı bilgisayardan değiştirilebilir.")));
    return;
  }
  $("#logout").hidden = !s.password_enabled; // şifre konunca/kalkınca çıkış düğmesi de güncellensin
  body.replaceChildren(passwordSection(s), networkSection(s), autostartSection(s));
}

const section = (title, ...children) =>
  el("section", { class: "group settings-group" }, el("h3", { class: "group-title" }, title), ...children);

const passwordInput = (placeholder, autocomplete) =>
  el("input", { type: "password", placeholder, autocomplete, maxLength: 256 });

// ------------------------------------------------------------------ şifre

function passwordSection(s) {
  const current = s.password_enabled ? passwordInput(t("Mevcut şifre"), "current-password") : null;
  const next = passwordInput(t("Yeni şifre (en az {n} karakter)", { n: s.min_password }), "new-password");
  const repeat = passwordInput(t("Yeni şifre (tekrar)"), "new-password");

  const save = el("button", {
    type: "button", class: "btn primary small",
    onclick: (e) => busy(e.currentTarget, async () => {
      if (next.value.length < s.min_password) throw new Error(t("Şifre en az {n} karakter olmalı.", { n: s.min_password }));
      if (next.value !== repeat.value) throw new Error(t("Şifreler aynı değil."));
      const result = await api.setPassword(current?.value ?? null, next.value);
      toast(result.message);
      await render();
    }),
  }, s.password_enabled ? t("Şifreyi değiştir") : t("Şifre koy"));

  const remove = s.password_enabled && el("button", {
    type: "button", class: "btn ghost danger small",
    onclick: (e) => busy(e.currentTarget, async () => {
      if (!current.value) throw new Error(t("Şifreyi kaldırmak için mevcut şifreyi yazın."));
      if (!confirm(t("Panel şifresi kaldırılsın mı?"))) return;
      const result = await api.removePassword(current.value);
      toast(result.message);
      await render();
    }),
  }, t("Şifreyi kaldır"));

  return section(t("Panel şifresi"),
    el("p", { class: "muted hint" }, s.password_enabled
      ? t("Panel şifreyle korunuyor. Şifreyi değiştirince diğer cihazlardaki oturumlar kapanır.")
      : t("Panel şifresiz açılıyor. Yalnızca bu bilgisayardan açılabildiği sürece sorun değil; diğer cihazlardan erişim için şifre gerekir.")),
    el("div", { class: "fields" }, current, next, repeat),
    el("div", { class: "inline settings-actions" }, remove, el("span", { class: "spacer" }), save));
}

// ------------------------------------------------------------------ ağ

function networkSection(s) {
  const lan = el("input", { type: "checkbox", role: "switch", checked: s.lan_access, disabled: !s.password_enabled && !s.lan_access });
  const port = el("input", { type: "number", min: 1024, max: 65535, value: s.port, class: "port-input" });
  const addresses = s.addresses.map((ip) => `http://${ip}:${s.port}`);

  const save = el("button", {
    type: "button", class: "btn primary small",
    onclick: (e) => busy(e.currentTarget, async () => {
      const wanted = { port: Number(port.value), lan_access: lan.checked };
      if (wanted.port === s.port && wanted.lan_access === s.lan_access) return toast(t("Değişiklik yok."));
      if (!s.local && !wanted.lan_access && !confirm(t("Bu cihazdan panele erişim kesilecek. Devam edilsin mi?")))
        return;
      if (!confirm(t("Panel birkaç saniyeliğine yeniden başlayacak. Devam edilsin mi?"))) return;
      const result = await api.setNetwork(wanted);
      if (result.firewall === "skipped") {
        toast(t("Güvenlik duvarı kuralı eklenemedi. Diğer cihazlar bağlanamazsa bu ayarı panelin çalıştığı bilgisayardan kaydedin."), false);
      } else if (result.firewall !== "ok") {
        toast(result.firewall, false);
      }
      if (!s.local && !wanted.lan_access) {
        body.replaceChildren(el("p", { class: "message ok" }, t("Kaydedildi. Panel artık yalnızca kendi bilgisayarından açılır.")));
        return;
      }
      await reopenAt(wanted.port);
    }),
  }, t("Kaydet"));

  return section(t("Ağ"),
    el("label", { class: "row switch settings-row" },
      el("span", {}, t("Telefon ve diğer cihazlardan erişim")), lan),
    !s.password_enabled && !s.lan_access && el("p", { class: "muted hint" }, t("Önce bir panel şifresi belirleyin.")),
    s.lan_access && addresses.length > 0 && el("p", { class: "muted hint" },
      t("Ev ağındaki cihazlardan: {addresses}", { addresses: addresses.join(" · ") })),
    el("label", { class: "field compact" }, t("Port"), port),
    el("p", { class: "muted hint" }, t("Dışarıdan (ev ağı dışından) erişim için panel internete açılmaz; Tailscale gibi bir VPN kullanın.")),
    el("div", { class: "inline settings-actions" }, el("span", { class: "spacer" }), save));
}

/** Panel yeniden başlarken bekler, sonra (gerekirse yeni porttan) sayfayı yeniden açar. */
async function reopenAt(port, tries = 40) {
  body.replaceChildren(el("p", { class: "muted" }, t("Panel yeniden başlatılıyor…")));
  const origin = `${location.protocol}//${location.hostname}:${port}`;
  await sleep(1500);
  for (let i = 0; i < tries; i++) {
    try {
      await fetch(`${origin}/api/auth/status`, { mode: "no-cors", cache: "no-store" });
      // Port değişince tarayıcının bu adrese ait kayıtları (dil seçimi) yeni adrese taşınmaz: dili adresle ilet
      location.href = `${origin}/?lang=${lang}${location.hash}`;
      return;
    } catch {
      await sleep(1000);
    }
  }
  body.replaceChildren(el("p", { class: "message fail" }, t("Panel yeni adreste yanıt vermedi: {url}", { url: origin })));
}

// ------------------------------------------------------------------ otomatik başlatma

const MODES = [
  ["off", t("Kapalı"), t("Paneli kendiniz açarsınız (baslat.bat).")],
  ["logon", t("Oturum açınca"), t("Windows'a giriş yapınca saatin yanındaki simgeyle arka planda başlar.")],
  ["boot", t("Bilgisayar açılınca"), t("Kimse oturum açmasa da arka planda başlar (ev sunucusu için). İlk açışta Windows yönetici onayı ister; onay yalnızca bu kurulum için kullanılır.")],
];

function autostartSection(s) {
  if (!s.autostart_supported) {
    return section(t("Otomatik başlatma"), el("p", { class: "muted hint" }, t("Yalnızca Windows'ta ayarlanabilir.")));
  }
  const bootReachable = s.can_elevate || s.background;
  const options = MODES.map(([mode, label, help]) => {
    const disabled = mode === "boot" && s.autostart !== "boot" && !bootReachable;
    const input = el("input", { type: "radio", name: "autostart", value: mode, checked: s.autostart === mode, disabled });
    input.addEventListener("change", () => changeAutostart(s, mode, options));
    return el("label", { class: `choice${disabled ? " disabled" : ""}` }, input,
      el("span", {}, el("strong", {}, label), el("small", {}, help),
        disabled ? el("small", {}, t("Bu seçeneği panelin çalıştığı bilgisayardan açın.")) : null));
  });
  return section(t("Otomatik başlatma"),
    s.background && el("p", { class: "muted hint" }, t("Panel şu an bilgisayar açılınca başlatılmış olarak arka planda çalışıyor.")),
    el("div", { class: "choices" }, options));
}

async function changeAutostart(s, mode, options) {
  const inputs = options.map((o) => o.querySelector("input"));
  inputs.forEach((i) => (i.disabled = true));
  const toBoot = mode === "boot" && !s.background;
  if (toBoot) toast(t("Windows onay penceresini onaylayın. Panel arka plana geçerken sayfa birkaç saniye kopabilir."));
  let handover = false;
  try {
    handover = Boolean((await api.setAutostart(mode)).handover);
    toast(t("Kaydedildi."));
  } catch (error) {
    // Arka plana geçerken bu panel kapanır; bağlantı kopması beklenen bir durum
    handover = toBoot && error instanceof TypeError;
    if (!handover) toast(error.message, false);
  }
  // Bu panel kapanıyor; aynı portta görevin başlattığı panel açılınca sayfa ona bağlanır
  if (handover) await reopenAt(Number(location.port || (location.protocol === "https:" ? 443 : 80)), 90);
  else await render();
}
