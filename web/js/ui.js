// Küçük ortak yardımcılar.

import { locale, t } from "./i18n.js";

export const $ = (selector, root = document) => root.querySelector(selector);

/** el("button", { class: "btn", onclick }, "Metin") */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

let toastTimer;
export function toast(message, ok = true) {
  const box = $("#toast");
  box.textContent = message;
  box.className = `toast ${ok ? "ok" : "fail"}`;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), ok ? 3000 : 8000);
}

/** Düğmeyi iş bitene kadar kilitler; hata olursa kullanıcıya gösterir. */
export async function busy(button, work) {
  if (button) button.disabled = true;
  try {
    return await work();
  } catch (error) {
    toast(error.message, false);
    return undefined;
  } finally {
    if (button) button.disabled = false;
  }
}

export const pad = (n) => String(n).padStart(2, "0");
export const clock = (epoch, seconds = true) => {
  const d = new Date(epoch * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}${seconds ? `:${pad(d.getSeconds())}` : ""}`;
};
export const duration = (s) =>
  s < 60 ? t("{n} sn", { n: s })
    : s < 3600 ? t("{n} dk", { n: Math.round(s / 60) })
      : t("{n} sa", { n: (s / 3600).toFixed(1) });
export const dayLabel = (isoDay) =>
  new Date(`${isoDay}T00:00`).toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "long" });

/** Klavye kısayollarında yazı alanlarını atlamak için. */
export const isTyping = (event) =>
  event.target instanceof Element && Boolean(event.target.closest("input, select, textarea, [contenteditable]"));

document.addEventListener("click", (event) => {
  const closer = event.target.closest("[data-close]");
  if (closer) closer.closest("dialog").close();
});
