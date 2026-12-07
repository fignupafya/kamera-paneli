// İngilizce çeviriler. Anahtar: koddaki Türkçe metin; {ad} gibi yer tutucular aynen korunmalı.
// Sunucudan gelen metinler (kamera türleri, ayarlar, hata mesajları) app/translations/en.py'de.

export const EN = {
  // sayfa ve üst çubuk
  "Kameralar": "Cameras",
  "Giriş · Kameralar": "Sign in · Cameras",
  "Dil": "Language",
  "Kamera ekle": "Add camera",
  "Oturumu kapat": "Sign out",
  "Çıkış": "Sign out",

  // giriş
  "Devam etmek için panel şifresini girin.": "Enter the panel password to continue.",
  "Şifre": "Password",
  "Bu cihazda beni hatırla (30 gün)": "Remember me on this device (30 days)",
  "Giriş yap": "Sign in",
  "Şifremi unuttum": "Forgot password",
  "Yeni şifre": "New password",
  "Panelin çalıştığı bu bilgisayardan yeni bir şifre belirleyebilirsiniz. Diğer cihazlardaki oturumlar kapanır.":
    "On this computer (where the panel runs) you can set a new password. Other devices are signed out.",
  "Yeni şifre (en az 8 karakter)": "New password (at least 8 characters)",
  "Şifreyi kaydet": "Save password",
  "Girişe dön": "Back to sign in",
  "Şifre kaydedilemedi.": "The password could not be saved.",
  "Giriş yapılamadı.": "Could not sign in.",
  "Panele ulaşılamadı.": "Could not reach the panel.",
  "Giriş yapmanız gerekiyor.": "You need to sign in.",
  "İstek başarısız ({status})": "Request failed ({status})",

  // görünümler
  "Görünümler": "Views",
  "Kendi kamera düzeninizi oluşturun": "Create your own camera layout",
  "Yeni görünüm": "New view",
  "Yeni görünüm {n}": "New view {n}",
  "Düzenle": "Edit",
  "Ad": "Name",
  "Sütun": "Columns",
  "Otomatik": "Auto",
  "Görünümü sil": "Delete view",
  "Vazgeç": "Cancel",
  "Bitti": "Done",
  "Ekle:": "Add:",
  "Kutuları sürükleyerek ya da ◀ ▶ ile sıralayın.": "Drag the tiles or use ◀ ▶ to reorder.",
  "Öne al": "Move earlier",
  "Arkaya al": "Move later",
  "Bu görünümden çıkar": "Remove from this view",
  "Bütün kameralar bu görünümde.": "All cameras are in this view.",
  "Görünüm kaydedildi.": "View saved.",
  "Görünüm silindi.": "View deleted.",
  '"{name}" görünümü silinsin mi? Kameralar silinmez.': 'Delete the "{name}" view? Cameras are not deleted.',
  '"{name}" görünümünde kamera yok.': 'There are no cameras in the "{name}" view.',
  "Henüz kamera eklenmedi.": "No cameras added yet.",

  // ızgara
  "Tam ekran": "Fullscreen",
  "Kamera ayarları": "Camera settings",
  "{name} kamerasını aç": "Open {name}",

  // kamera sayfası
  "Izgara": "Grid",
  "Izgaraya dön (Esc)": "Back to grid (Esc)",
  "Kamera seç": "Choose camera",
  "Kameranın hoparlöründen konuşun": "Speak through the camera's speaker",
  "Konuş": "Talk",
  "Konuşmayı bitir": "Stop talking",
  "Önceki kamera (←)": "Previous camera (←)",
  "Sonraki kamera (→)": "Next camera (→)",
  "Tam ekran (F)": "Fullscreen (F)",
  "Önceki kayıt": "Previous recording",
  "Sonraki kayıt": "Next recording",
  "Görüntü donuyor mu?": "Video freezing?",
  "Görüntü donuyorsa kaydı her tarayıcıda çalışan 720p biçimde açar":
    "If the video freezes, opens the recording in a 720p format that plays in every browser",
  "Canlıya dön": "Back to live",
  "Canlı": "Live",
  "Kontroller": "Controls",
  "Kayıtlar": "Recordings",
  "Kayıt · {time}": "Recording · {time}",
  "Kayıt kameranın hafızasından alınıyor…": "Fetching the recording from the camera…",
  "Kayıt bu tarayıcıya uygun biçime çevriliyor…": "Converting the recording for this browser…",
  "Kayıt alınamadı ({status}).": "Could not fetch the recording ({status}).",
  "Tarayıcınız bu kaydı oynatırken donuyordu; uyumlu biçime geçildi.":
    "Your browser was freezing on this recording; switched to the compatible format.",
  "Tarayıcı mikrofonu yalnızca güvenli bağlantıda verir: paneli bu bilgisayarda http://localhost:8080 adresinden açın.":
    "Browsers only allow the microphone over a secure connection: open the panel at http://localhost:8080 on this computer.",
  "Önceki gün": "Previous day",
  "Sonraki gün": "Next day",
  "Gün": "Day",
  "Yükleniyor…": "Loading…",
  "Kayıt yok": "No recordings",
  "Kameranın hafızasında kayıt bulunamadı.": "No recordings found on the camera.",
  "Bu gün kayıt yok.": "No recordings on this day.",
  "{n} sn": "{n} s",
  "{n} dk": "{n} min",
  "{n} sa": "{n} h",

  // canlı görüntü
  "Bağlanıyor…": "Connecting…",
  "Kamera kullanıcı adı/şifreyi kabul etmedi. Bağlantı durduruldu; Düzenle'den bilgileri kontrol edin.":
    "The camera rejected the username/password. Connection stopped; check the details under Edit.",
  "Kameraya ulaşılamıyor (kapalı ya da IP değişmiş olabilir). Yeniden deneniyor…":
    "Camera unreachable (it may be off or its IP may have changed). Retrying…",
  "Görüntü alınamadı: {error}": "Could not get video: {error}",
  "Canlı görüntü sunucusuna bağlanılamadı.": "Could not connect to the live video server.",
  "Canlı görüntü için bağlantı bilgisi eksik. Düzenle'den tamamlayın.":
    "Connection details for live video are missing. Complete them under Edit.",
  "Canlı görüntü sunucusu (go2rtc) kurulu değil. Paneli start.bat ile açın.":
    "The live video server (go2rtc) is not installed. Start the panel with start.bat.",
  "Canlı görüntü sunucusu (go2rtc) çalışmıyor. Paneli kapatıp yeniden açmayı deneyin.":
    "The live video server (go2rtc) is not running. Try closing and reopening the panel.",
  "Yayın durduruldu: {problem}": "Stream stopped: {problem}",

  // kontroller
  "Kamera ayarları okunuyor…": "Reading camera settings…",
  "Tekrar dene": "Try again",
  "Yön": "Direction",
  "Kayıtlı konumlar": "Saved positions",
  "Komutlar": "Commands",
  "Bu kameranın ayarlanabilir bir özelliği yok.": "This camera has no adjustable features.",
  "{label}: tamam.": "{label}: done.",
  "Bir basışta dönme miktarı": "Rotation per press",
  "Yukarı": "Up",
  "Sola": "Left",
  "Sağa": "Right",
  "Aşağı": "Down",
  "Bu konuma bir ad verin": "Name this position",
  "Konum için bir ad yazın.": "Enter a name for the position.",
  "Konum kaydedildi.": "Position saved.",
  '"{name}" konumunu sil': 'Delete position "{name}"',
  '"{name}" konumu silinsin mi?': 'Delete position "{name}"?',
  "Henüz kayıtlı konum yok.": "No saved positions yet.",

  // kamera formu
  "Kapat": "Close",
  "Örn. Bahçe": "e.g. Garden",
  "Tür": "Type",
  "Sil": "Delete",
  "Bağlantıyı dene": "Test connection",
  "Kaydet": "Save",
  "Yeni kamera": "New camera",
  "{name} — düzenle": "{name} — edit",
  "Gelişmiş (isteğe bağlı)": "Advanced (optional)",
  "Kayıtlı (değiştirmek için yazın)": "Saved (type to change)",
  "Deneniyor…": "Testing…",
  "Kaydedildi.": "Saved.",
  "Silindi.": "Deleted.",
  '"{name}" silinsin mi?': 'Delete "{name}"?',
  "{name} silinsin mi?": "Delete {name}?",

  // ayarlar
  "Ayarlar": "Settings",
  "Panel şifresi": "Panel password",
  "Mevcut şifre": "Current password",
  "Yeni şifre (en az {n} karakter)": "New password (at least {n} characters)",
  "Yeni şifre (tekrar)": "New password (again)",
  "Şifre en az {n} karakter olmalı.": "The password must be at least {n} characters.",
  "Şifreler aynı değil.": "The passwords do not match.",
  "Şifreyi değiştir": "Change password",
  "Şifre koy": "Set password",
  "Şifreyi kaldır": "Remove password",
  "Şifreyi kaldırmak için mevcut şifreyi yazın.": "Enter the current password to remove it.",
  "Panel şifresi kaldırılsın mı?": "Remove the panel password?",
  "Panel şifreyle korunuyor. Şifreyi değiştirince diğer cihazlardaki oturumlar kapanır.":
    "The panel is password-protected. Changing the password signs out other devices.",
  "Panel şifresiz açılıyor. Yalnızca bu bilgisayardan açılabildiği sürece sorun değil; diğer cihazlardan erişim için şifre gerekir.":
    "The panel opens without a password. That is fine while only this computer can open it; access from other devices needs a password.",
  "Panel şifresi yokken ayarlar yalnızca panelin çalıştığı bilgisayardan değiştirilebilir.":
    "Without a panel password, settings can only be changed on the computer running the panel.",
  "Ağ": "Network",
  "Telefon ve diğer cihazlardan erişim": "Access from phones and other devices",
  "Önce bir panel şifresi belirleyin.": "Set a panel password first.",
  "Ev ağındaki cihazlardan: {addresses}": "From devices on your home network: {addresses}",
  "Port": "Port",
  "Dışarıdan (ev ağı dışından) erişim için panel internete açılmaz; Tailscale gibi bir VPN kullanın.":
    "For access from outside your home, the panel is not opened to the internet; use a VPN such as Tailscale.",
  "Değişiklik yok.": "Nothing changed.",
  "Bu cihazdan panele erişim kesilecek. Devam edilsin mi?": "This device will lose access to the panel. Continue?",
  "Panel birkaç saniyeliğine yeniden başlayacak. Devam edilsin mi?": "The panel will restart for a few seconds. Continue?",
  "Güvenlik duvarı kuralı eklenemedi. Diğer cihazlar bağlanamazsa bu ayarı panelin çalıştığı bilgisayardan kaydedin.":
    "The firewall rule could not be added. If other devices cannot connect, save this setting on the computer running the panel.",
  "Kaydedildi. Panel artık yalnızca kendi bilgisayarından açılır.": "Saved. The panel now only opens on its own computer.",
  "Panel yeniden başlatılıyor…": "Restarting the panel…",
  "Panel yeni adreste yanıt vermedi: {url}": "The panel did not answer at the new address: {url}",
  "Otomatik başlatma": "Start automatically",
  "Yalnızca Windows'ta ayarlanabilir.": "Only available on Windows.",
  "Kapalı": "Off",
  "Paneli kendiniz açarsınız (start.bat).": "You start the panel yourself (start.bat).",
  "Oturum açınca": "When I sign in",
  "Windows'a giriş yapınca saatin yanındaki simgeyle arka planda başlar.":
    "Starts in the background with the icon next to the clock when you sign in to Windows.",
  "Bilgisayar açılınca": "When the computer starts",
  "Kimse oturum açmasa da arka planda başlar (ev sunucusu için). İlk açışta Windows yönetici onayı ister; onay yalnızca bu kurulum için kullanılır.":
    "Starts in the background even if nobody signs in (for a home server). The first time, Windows asks for administrator approval, used only for this setup.",
  "Bu seçeneği panelin çalıştığı bilgisayardan açın.": "Turn this on from the computer running the panel.",
  "Panel şu an bilgisayar açılınca başlatılmış olarak arka planda çalışıyor.":
    "The panel is currently running in the background, started with the computer.",
  "Windows onay penceresini onaylayın. Panel arka plana geçerken sayfa birkaç saniye kopabilir.":
    "Approve the Windows prompt. The page may disconnect for a few seconds while the panel moves to the background.",
};
