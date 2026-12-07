// Arayüzün dili. Kaynak dil Türkçe: metinler kodda Türkçe yazılır, çevirileri i18n-en.js'te durur.
// Çevirisi olmayan metin Türkçe görünür. Seçim tarayıcıda saklanır; ilk açılışta tarayıcının diline bakılır.
// Sunucu da her istekte bu dili alır (X-Lang) ve kendi mesajlarını o dilde gönderir.

import { EN } from "./i18n-en.js";

const STORAGE_KEY = "kamera-paneli:lang";
export const LANGUAGES = { tr: "Türkçe", en: "English" };
const DICTIONARIES = { en: EN };

function detect() {
  // Ayarlar'da port değişince dil seçimi yeni adrese ?lang= ile taşınır
  const fromUrl = new URLSearchParams(location.search).get("lang");
  if (fromUrl in LANGUAGES) {
    localStorage.setItem(STORAGE_KEY, fromUrl);
    history.replaceState(null, "", location.pathname + location.hash);
  }
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved in LANGUAGES) return saved;
  return (navigator.language || "").toLowerCase().startsWith("tr") ? "tr" : "en";
}

export const lang = detect();
export const locale = lang === "tr" ? "tr-TR" : "en-GB"; // tarih ve saat biçimi
document.documentElement.lang = lang;

/** t("{name} silinsin mi?", { name }) */
export function t(text, vars = {}) {
  const translated = DICTIONARIES[lang]?.[text] ?? text;
  return translated.replace(/\{(\w+)\}/g, (match, key) => (key in vars ? vars[key] : match));
}

export function setLanguage(code) {
  localStorage.setItem(STORAGE_KEY, code);
  location.reload(); // her şey seçilen dille yeniden kurulsun
}

const ATTRIBUTES = ["title", "placeholder", "aria-label"];

/** HTML'deki sabit metinleri ve title/placeholder/aria-label özniteliklerini çevirir. */
export function translatePage(root = document) {
  if (lang === "tr") return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.parentElement?.closest("script, style")) continue;
    const text = node.textContent.trim();
    if (text && DICTIONARIES[lang][text]) node.textContent = node.textContent.replace(text, t(text));
  }
  const elements = root.querySelectorAll ? root.querySelectorAll(ATTRIBUTES.map((a) => `[${a}]`).join(",")) : [];
  for (const element of elements) {
    for (const attribute of ATTRIBUTES) {
      const value = element.getAttribute(attribute);
      if (value) element.setAttribute(attribute, t(value));
    }
  }
  if (root === document) document.title = t(document.title);
  for (const template of root.querySelectorAll ? root.querySelectorAll("template") : []) translatePage(template.content);
}

/** Dil seçici: <select> öğesini doldurur. */
export function languagePicker(select) {
  select.replaceChildren(...Object.entries(LANGUAGES).map(([code, name]) => new Option(name, code)));
  select.value = lang;
  select.addEventListener("change", () => setLanguage(select.value));
}
