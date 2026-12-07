// Canlı görüntü oynatıcısı: go2rtc'nin VideoRTC bileşeni, sayfanın içine gömülü (iframe yok).
//
// go2rtc'nin hazır oynatıcı sayfası yerine temel bileşen kullanılır; böylece görünüm, tam ekran ve
// hata mesajları bizim elimizde olur. Kamera bilgileri reddederse (401) bileşen kendiliğinden
// 15 saniyede bir yeniden bağlanmaya çalışır; bu kilitlenmeye yol açabileceği için o durumda durdurulur.
// Panel de aynı durumda yayını sunucu tarafında kapatır ("panel-stopped" mesajı, bkz. app/live_proxy.py).

import { el } from "./ui.js";
import { t } from "./i18n.js";

let loading = null;

/** go2rtc'den oynatıcı kodunu yükler (bir kez). Sunucu çalışmıyorsa false döner. */
export function loadPlayer() {
  // go2rtc dışarıya kapalı: oynatıcı kodu ve görüntü panelin kendi adresinden (ve şifresiyle) gelir.
  loading ??= import("/api/live/video-rtc.js")
    .then(({ VideoRTC }) => {
      customElements.define("live-video", class extends VideoRTC {
        oninit() {
          super.oninit();
          this.video.controls = this.dataset.controls === "1";
          this.video.muted = this.dataset.unmuted !== "1"; // konuşurken karşı tarafı da duyun
          this.status = el("div", { class: "live-status" });
          this.append(this.status);
          this.video.addEventListener("playing", () => this.show(""));
        }

        onconnect() {
          if (this.stopped) return false; // ölümcül hatadan sonra yeniden bağlanma
          const started = super.onconnect();
          if (started && this.video.paused) this.show(t("Bağlanıyor…"));
          return started;
        }

        onopen() {
          const result = super.onopen();
          this.onmessage.ui = (msg) => {
            if (msg.type === "error") this.fail(String(msg.value));
            else if (msg.type === "panel-stopped") this.halt(String(msg.value)); // panel yayını durdurdu
          };
          return result;
        }

        halt(problem) {
          this.stopped = true; // sunucu bu kameraya bağlanmıyor: tekrar denemenin anlamı yok
          this.ondisconnect();
          this.show(problem ? t("Yayın durduruldu: {problem}", { problem }) : t("Canlı görüntü sunucusuna bağlanılamadı."), true);
        }

        fail(error) {
          if (/\b401\b|unauthori[sz]ed|auth|wrong user|user\/pass|password/i.test(error)) {
            this.stopped = true; // yanlış bilgiyle tekrar tekrar bağlanmak kamerayı kilitler
            this.ondisconnect();
            this.show(t("Kamera kullanıcı adı/şifreyi kabul etmedi. Bağlantı durduruldu; Düzenle'den bilgileri kontrol edin."), true);
          } else if (/refused|timeout|no route|unreachable|i\/o/i.test(error)) {
            this.show(t("Kameraya ulaşılamıyor (kapalı ya da IP değişmiş olabilir). Yeniden deneniyor…"), true);
          } else {
            this.show(t("Görüntü alınamadı: {error}", { error }), true);
          }
        }

        show(text, problem = false) {
          this.status.textContent = text;
          this.status.hidden = !text;
          this.status.classList.toggle("problem", problem);
        }
      });
      return true;
    })
    .catch(() => false);
  return loading;
}

/**
 * Bir yayın için oynatıcı öğesi.
 * `controls`: ses/oynat düğmeleri gösterilsin mi.  `talk`: mikrofon sesi kameraya gönderilsin mi (iki yönlü ses).
 */
export function createLive(streamName, { controls = false, talk = false } = {}) {
  if (!customElements.get("live-video")) {
    return el("div", { class: "live-status problem" }, t("Canlı görüntü sunucusuna bağlanılamadı."));
  }
  const player = document.createElement("live-video");
  player.className = "live";
  player.dataset.controls = controls ? "1" : ""; // oninit (sayfaya eklenince) okur
  if (talk) {
    player.media = "video,audio,microphone"; // tarayıcı mikrofon izni ister; ses WebRTC ile kameraya gider
    player.dataset.unmuted = "1";
  }
  player.src = `/api/live/ws?src=${encodeURIComponent(streamName)}`; // oynatıcı ws://<panel>/... yapar
  return player;
}
