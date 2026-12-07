// Sunucu API'si. Arayüzün geri kalanı fetch'i doğrudan kullanmaz (kayıt videoları hariç: onlar da langHeaders kullanır).

import { lang, t } from "./i18n.js";

/** Sunucu mesajlarını (hatalar, etiketler) seçili dilde göndersin. */
export const langHeaders = { "X-Lang": lang };

async function request(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: { ...langHeaders, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/auth/")) {
    location.href = "/login.html"; // oturum bitti ya da şifre değişti
    throw new Error(t("Giriş yapmanız gerekiyor."));
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = typeof data.detail === "string" ? data.detail : t("İstek başarısız ({status})", { status: res.status });
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}

const cam = (id) => `/cameras/${encodeURIComponent(id)}`;

export const api = {
  authStatus: () => request("GET", "/auth/status"),
  login: (password, remember) => request("POST", "/auth/login", { password, remember }),
  logout: () => request("POST", "/auth/logout"),

  settings: () => request("GET", "/settings"),
  setPassword: (current, password) => request("POST", "/settings/password", { current, new: password }),
  removePassword: (current) => request("POST", "/settings/password/off", { current }),
  setNetwork: (network) => request("PUT", "/settings/network", network),
  setAutostart: (mode) => request("PUT", "/settings/autostart", { mode }),

  status: () => request("GET", "/status"),
  kinds: () => request("GET", "/kinds"),
  checkDraft: (draft) => request("POST", "/check", draft),

  views: () => request("GET", "/views"),
  createView: (view) => request("POST", "/views", view),
  updateView: (id, view) => request("PUT", `/views/${encodeURIComponent(id)}`, view),
  deleteView: (id) => request("DELETE", `/views/${encodeURIComponent(id)}`),

  cameras: () => request("GET", "/cameras"),
  create: (camera) => request("POST", "/cameras", camera),
  update: (id, camera) => request("PUT", cam(id), camera),
  remove: (id) => request("DELETE", cam(id)),

  controls: (id) => request("GET", `${cam(id)}/controls`),
  setControl: (id, key, value) => request("PUT", `${cam(id)}/controls/${key}`, { value }),
  runAction: (id, key) => request("POST", `${cam(id)}/actions/${key}`),
  move: (id, dx, dy) => request("POST", `${cam(id)}/move`, { dx, dy }),
  savePreset: (id, name) => request("POST", `${cam(id)}/presets`, { name }),
  gotoPreset: (id, presetId) => request("POST", `${cam(id)}/presets/${encodeURIComponent(presetId)}/goto`),
  deletePreset: (id, presetId) => request("DELETE", `${cam(id)}/presets/${encodeURIComponent(presetId)}`),

  recordingDays: (id) => request("GET", `${cam(id)}/recordings/days`),
  recordings: (id, day) => request("GET", `${cam(id)}/recordings?day=${day}`),
  recordingUrl: (id, rec, compatible = false) =>
    `/api${cam(id)}/recordings/${rec.start}-${rec.end}.mp4${compatible ? "?uyumlu=1" : ""}`,
};
