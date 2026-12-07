// Başlangıç ve yönlendirme:  #/  bütün kameralar   #/kamera/<id>  tek kamera

import { api } from "./api.js";
import { isArranging } from "./arrange.js";
import { hideCamera, showCamera } from "./camera.js";
import { openEditor, setupEditor } from "./editor.js";
import { hideHome, showHome } from "./home.js";
import { languagePicker, translatePage } from "./i18n.js";
import { fillIcons } from "./icons.js";
import { loadPlayer } from "./live.js";
import { openSettings } from "./settings.js";
import { findCamera, loadState } from "./state.js";

function route() {
  const match = location.hash.match(/^#\/kamera\/([^/]+)/);
  const id = match && decodeURIComponent(match[1]);
  if (id && findCamera(id)) {
    hideHome();
    showCamera(id);
  } else {
    if (id) history.replaceState(null, "", "#/"); // silinmiş/bilinmeyen kamera
    hideCamera();
    showHome();
  }
}

/** Kaydet/sil sonrası: listeyi tazele; silinen kameranın sayfasındaysak ana sayfaya dön. */
async function afterEdit() {
  await loadState();
  rerender();
}

function rerender() {
  // Açık kamera sayfası yeniden kurulmasın diye önce kapatılır (yeni bilgilerle yeniden açılır).
  hideCamera();
  route();
}

translatePage();
languagePicker(document.getElementById("language"));
fillIcons();
const auth = await api.authStatus();
document.getElementById("logout").hidden = !auth.enabled;
document.getElementById("open-settings").addEventListener("click", openSettings);
document.getElementById("logout").addEventListener("click", async () => {
  await api.logout().catch(() => {});
  location.href = "/login.html";
});
setupEditor(await api.kinds(), afterEdit);
document.querySelectorAll("#add-camera, [data-add-camera]").forEach((b) => b.addEventListener("click", () => openEditor()));
window.addEventListener("hashchange", route);
await loadState();
await loadPlayer();
route();

// Sunucu bir kameranın yayınını durdurduysa (ör. şifre geçersiz) sayfa açık kalsa da görünsün.
setInterval(async () => {
  if (isArranging()) return; // düzenlenmekte olan görünüm bozulmasın
  try {
    if (await loadState()) rerender();
  } catch {
    /* sunucu kapalıysa bir sonraki denemede */
  }
}, 60_000);
