// Tek kamera sayfası: sahne (canlı görüntü ya da kayıt), kameralar arası geçiş, tam ekran, yan panel.
//
// Kısayollar:  ← / →  önceki / sonraki kamera   F  tam ekran   Esc  tüm kameralar

import { langHeaders } from "./api.js";
import { renderControls } from "./controls.js";
import { openEditor } from "./editor.js";
import { t } from "./i18n.js";
import { fillIcons } from "./icons.js";
import { createRecordings } from "./recordings.js";
import { watchForFreeze } from "./freeze.js";
import { createLive } from "./live.js";
import { cameraHref, findCamera, navigationOrder, noLiveReason } from "./state.js";
import { $, clock, el, isTyping, toast } from "./ui.js";

const page = $("#camera-page");
const stage = $("#stage");
const liveSlot = $("#live-slot");
const video = $("#playback");
const message = $("#stage-message");
const side = $("#side");
const tabs = $("#side-tabs");
const panels = { controls: $("#side-controls"), recordings: $("#side-recordings") };

let current = null; // açık kamera

// ---------------------------------------------------------------- sayfa

export function showCamera(id) {
  const camera = findCamera(id);
  const switching = current?.id !== id;
  current = camera;
  page.hidden = false;
  renderSwitcher();
  $("#stage-name").textContent = camera.name;
  if (switching) {
    showLive();
    renderSide(camera);
  }
  if (sessionStorage.getItem("fullscreen-on-open")) {
    sessionStorage.removeItem("fullscreen-on-open");
    toggleFullscreen();
  }
}

export function hideCamera() {
  page.hidden = true;
  stopEverything();
  current = null;
  if (document.fullscreenElement) document.exitFullscreen();
  setPseudoFullscreen(false);
}

function stopEverything() {
  stopWatching();
  playing = null;
  liveSlot.replaceChildren(); // oynatıcı sayfadan çıkınca bağlantısını kapatır
  video.pause();
  video.removeAttribute("src");
  video.load();
}

/** Geçiş sırası seçili görünümü izler (kamera o görünümde yoksa "Tümü"). */
function renderSwitcher() {
  const list = navigationOrder(current.id);
  $("#switcher").replaceChildren(...list.map((camera) =>
    el("a", { href: cameraHref(camera), class: `pill${camera.id === current.id ? " active" : ""}`,
      "aria-current": camera.id === current.id ? "page" : null }, camera.name)));
  $("#switcher .active")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  $("#prev-camera").hidden = $("#next-camera").hidden = list.length < 2;
}

function step(offset) {
  const list = navigationOrder(current.id);
  if (list.length < 2) return;
  const index = list.findIndex((c) => c.id === current.id);
  location.hash = cameraHref(list[(index + offset + list.length) % list.length]);
}

// ---------------------------------------------------------------- sahne: canlı / kayıt

let talking = false; // mikrofon sesi kameraya gidiyor mu

function showLive({ talk = false } = {}) {
  stopEverything();
  talking = talk;
  video.hidden = true;
  $("#playback-bar").hidden = true;
  setBadge("live");
  const stream = current.streams.hd ?? current.streams.sd;
  showMessage(stream ? "" : noLiveReason(current), Boolean(current.problem));
  if (stream) liveSlot.append(createLive(stream, { controls: true, talk }));
  recordings?.markPlaying(null);
  updateTalkButton(Boolean(stream));
}

function updateTalkButton(live) {
  const button = $("#talk");
  button.hidden = !(live && current.features.talk);
  button.classList.toggle("active", talking);
  button.querySelector(".talk-label").textContent = talking ? t("Konuşmayı bitir") : t("Konuş");
}

$("#talk").addEventListener("click", () => {
  if (!talking && !(window.isSecureContext && navigator.mediaDevices?.getUserMedia)) {
    toast(t("Tarayıcı mikrofonu yalnızca güvenli bağlantıda verir: paneli bu bilgisayarda http://localhost:8080 adresinden açın."), false);
    return;
  }
  showLive({ talk: !talking }); // oynatıcı mikrofonla (ya da mikrofonsuz) yeniden bağlanır
});

function setBadge(kind, text = "") {
  const badge = $("#stage-badge");
  badge.className = `badge ${kind}`;
  badge.textContent = kind === "live" ? t("Canlı") : text;
}

function showMessage(text, problem = false) {
  message.hidden = !text;
  message.textContent = text;
  message.classList.toggle("problem", problem);
}

// Tarayıcı bir kaydı oynatamayıp donarsa (bkz. freeze.js) kayıt, her tarayıcıda çalışan 720p kopyayla
// kaldığı yerden sürer. Bir kez donma görülürse bu oturumda sonraki kayıtlar da doğrudan uyumlu açılır.
let preferCompatible = false;
let stopWatching = () => {};
let playing = null; // { recording, urlFor }

async function load(url, { resumeAt = 0, compatible = false } = {}) {
  stopWatching();
  video.hidden = true;
  showMessage(compatible ? t("Kayıt bu tarayıcıya uygun biçime çevriliyor…") : t("Kayıt kameranın hafızasından alınıyor…"));
  const res = await fetch(url, { headers: langHeaders }); // önce kamera indirsin / çevrilsin; hata varsa mesajını gösterebilelim
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    showMessage(data.detail ?? t("Kayıt alınamadı ({status}).", { status: res.status }), true);
    return false;
  }
  showMessage("");
  video.hidden = false;
  video.src = url;
  if (resumeAt) video.currentTime = resumeAt;
  await video.play().catch(() => {});
  $("#compat-play").hidden = compatible;
  if (!compatible) stopWatching = watchForFreeze(video, () => switchToCompatible(true));
  return true;
}

function switchToCompatible(automatic) {
  if (!playing) return;
  preferCompatible = true;
  if (automatic) toast(t("Tarayıcınız bu kaydı oynatırken donuyordu; uyumlu biçime geçildi."));
  load(playing.urlFor(true), { resumeAt: video.currentTime, compatible: true });
}

/** Kayıt modülünün sahneyi kullanması için verilen arayüz. */
const player = {
  async play(recording, urlFor, { hasPrev, hasNext }) {
    // Tapo kameralar aynı anda sınırlı bağlantı kabul eder: kayıt oynarken canlı yayın kapatılır.
    stopEverything();
    talking = false;
    updateTalkButton(false);
    $("#playback-bar").hidden = false;
    $("#prev-recording").disabled = !hasPrev;
    $("#next-recording").disabled = !hasNext;
    setBadge("recording", t("Kayıt · {time}", { time: clock(recording.start, false) }));
    playing = { recording, urlFor };
    return load(urlFor(preferCompatible), { compatible: preferCompatible });
  },
  live: showLive,
};

$("#compat-play").addEventListener("click", () => switchToCompatible(false));

video.addEventListener("ended", () => recordings?.playNext());
$("#back-to-live").addEventListener("click", () => showLive());
$("#prev-recording").addEventListener("click", () => recordings?.playPrevious());
$("#next-recording").addEventListener("click", () => recordings?.playNext());

// ---------------------------------------------------------------- tam ekran

// Tarayıcı tam ekrana izin vermezse (ör. iPhone) sahne pencerenin tamamını kaplar.
const setPseudoFullscreen = (on) => stage.classList.toggle("is-fullscreen", on);
const inFullscreen = () => document.fullscreenElement === stage || stage.classList.contains("is-fullscreen");

function toggleFullscreen() {
  if (document.fullscreenElement) return document.exitFullscreen();
  if (inFullscreen()) return setPseudoFullscreen(false);
  if (!stage.requestFullscreen) return setPseudoFullscreen(true);
  stage.requestFullscreen().catch(() => setPseudoFullscreen(true));
  // Bazı ortamlarda istek ne kabul ne ret alır: kısa süre sonra hâlâ tam ekran değilse yedeğe geç.
  setTimeout(() => !document.fullscreenElement && setPseudoFullscreen(true), 800);
}

document.addEventListener("fullscreenchange", () => setPseudoFullscreen(document.fullscreenElement === stage));
$("#fullscreen").addEventListener("click", toggleFullscreen);
$("#prev-camera").addEventListener("click", () => step(-1));
$("#next-camera").addEventListener("click", () => step(1));
$("#edit-current").addEventListener("click", () => current && openEditor(current));

document.addEventListener("keydown", (event) => {
  if (page.hidden || isTyping(event) || event.ctrlKey || event.metaKey || event.altKey || $("dialog[open]")) return;
  if (event.key === "ArrowLeft") step(-1);
  else if (event.key === "ArrowRight") step(1);
  else if (event.key === "f" || event.key === "F") toggleFullscreen();
  else if (event.key === "Escape" && inFullscreen() && !document.fullscreenElement) setPseudoFullscreen(false);
  else if (event.key === "Escape" && !document.fullscreenElement) location.hash = "#/";
  else return;
  event.preventDefault();
});

// ---------------------------------------------------------------- yan panel

let recordings = null;

function renderSide(camera) {
  recordings = camera.features.recordings ? createRecordings(panels.recordings, camera, player) : null;
  const available = [
    camera.features.controls && ["controls", t("Kontroller"), () => renderControls(panels.controls, camera)],
    camera.features.recordings && ["recordings", t("Kayıtlar"), () => recordings.load()],
  ].filter(Boolean);

  side.hidden = available.length === 0;
  $("#camera-layout").classList.toggle("with-side", available.length > 0);
  tabs.replaceChildren(...available.map(([key, label, load]) => {
    const tab = el("button", { class: "tab", role: "tab", onclick: () => select(key, tab, load) }, label);
    return tab;
  }));
  tabs.hidden = available.length < 2;
  for (const panel of Object.values(panels)) panel.hidden = true;
  tabs.firstElementChild?.click();
}

function select(key, tab, load) {
  for (const t of tabs.children) t.setAttribute("aria-selected", String(t === tab));
  for (const [name, panel] of Object.entries(panels)) panel.hidden = name !== key;
  load();
}

fillIcons(page);
