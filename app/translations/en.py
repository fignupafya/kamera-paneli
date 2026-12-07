"""İngilizce: sunucunun ürettiği metinler (form alanları, kamera ayarları, mesajlar, hatalar).

Anahtar, koddaki Türkçe metnin aynısıdır. {ad} yer tutucuları metnin değişen kısmıdır; aynı adla
çeviride kullanılır. Yeni bir metin eklendiğinde buraya da eklenmezse arayüzde Türkçe görünür.
"""

EN: dict[str, str] = {
    # ------------------------------------------------------------ kamera türleri ve form alanları
    "TP-Link Tapo (tüm özellikler)": "TP-Link Tapo (all features)",
    "ONVIF kamera (çoğu marka: döndürme, konumlar)": "ONVIF camera (most brands: pan/tilt, presets)",
    "RTSP kamera (yalnızca görüntü)": "RTSP camera (video only)",
    "IP adresi": "IP address",
    "TP-Link hesap şifresi": "TP-Link account password",
    "Kameranın sahibi olan TP-Link (Tapo uygulaması) hesabının şifresi. E-posta gerekmez: Tapo uygulaması da "
    "kameraya yerelde 'admin' kullanıcısı ve bu şifreyle bağlanır. Önce uygulamada Ben > Üçüncü Taraf "
    "Hizmetleri > Üçüncü Taraf Uyumluluğu'nu açın.":
        "Password of the TP-Link (Tapo app) account that owns the camera. No e-mail needed: the Tapo app also "
        "connects to the camera locally with the user 'admin' and this password. First enable Me > Third-Party "
        "Services > Third-Party Compatibility in the app.",
    "Kamera Hesabı kullanıcı adı": "Camera Account username",
    "Kamera Hesabı şifresi": "Camera Account password",
    "Gerekmedikçe boş bırakın. Tapo uygulaması > kamera > Ayarlar > Gelişmiş Ayarlar > Kamera Hesabı'nda "
    "ayrıca oluşturulan kullanıcı; yalnızca görüntü içindir. Doldurulursa canlı görüntü RTSP ile alınır.":
        "Leave empty unless needed. A separate user created in Tapo app > camera > Settings > Advanced Settings > "
        "Camera Account; for video only. If filled in, live video is taken over RTSP.",
    "ONVIF portu": "ONVIF port",
    "Çoğu kamerada 80; Tapo'da 2020, bazı DVR'larda 8899 ya da 8000.":
        "80 on most cameras; 2020 on Tapo, 8899 or 8000 on some DVRs.",
    "Kullanıcı adı": "Username",
    "Şifre": "Password",
    "Adres şablonu": "Address template",
    "Cihazınızın markası listedeyse seçin; RTSP adresi IP, kullanıcı ve şifreden otomatik kurulur.":
        "Pick your device's brand if it is listed; the RTSP address is built from IP, user and password.",
    "Adresi kendim yazacağım": "I'll type the address myself",
    "XMeye / NetSurveillance kayıt cihazı (DVR/NVR)": "XMeye / NetSurveillance recorder (DVR/NVR)",
    "TP-Link Tapo (Kamera Hesabı ile RTSP)": "TP-Link Tapo (RTSP with Camera Account)",
    "Hikvision / HiLook / EZVIZ": "Hikvision / HiLook / EZVIZ",
    "Dahua / Imou / Amcrest": "Dahua / Imou / Amcrest",
    "RTSP adresi": "RTSP address",
    "Örn. rtsp://kullanici:sifre@192.168.1.50:554/stream1 (şifre içerebileceği için gizli tutulur)":
        "E.g. rtsp://user:password@192.168.1.50:554/stream1 (kept hidden as it may contain a password)",
    "Düşük çözünürlüklü adres (isteğe bağlı)": "Low-resolution address (optional)",
    "Izgaradaki küçük görüntü için; boşsa ana adres kullanılır.":
        "For the small picture in the grid; the main address is used if empty.",
    "RTSP portu": "RTSP port",
    "Kanal": "Channel",
    "Kayıt cihazındaki kamera numarası (tek kameralarda 1).": "Camera number on the recorder (1 for single cameras).",

    # ------------------------------------------------------------ kontrol grupları ve ayarlar
    "Görüntü": "Picture",
    "Işık": "Light",
    "Ses": "Audio",
    "Algılama": "Detection",
    "Bildirim": "Notifications",
    "Komutlar": "Commands",
    "Gizlilik modu (görüntüyü kapat)": "Privacy mode (turn off video)",
    "Gece görüşü": "Night vision",
    "Kızılötesi (siyah-beyaz)": "Infrared (black and white)",
    "Renkli (ışık açık)": "Full colour (light on)",
    "Akıllı (hareket olunca renkli)": "Smart (colour on motion)",
    "Gündüz / gece modu": "Day / night mode",
    "Otomatik": "Automatic",
    "Hep gündüz": "Always day",
    "Hep gece": "Always night",
    "Hep gündüz (renkli)": "Always day (colour)",
    "Hep gece (kızılötesi)": "Always night (infrared)",
    "Görüntüyü ters çevir": "Flip image",
    "Lens düzeltme": "Lens distortion correction",
    "Işık (projektör)": "Light (spotlight)",
    "Durum ışığı (LED)": "Status light (LED)",
    "Mikrofon": "Microphone",
    "Mikrofon seviyesi": "Microphone level",
    "Hoparlör seviyesi": "Speaker level",
    "Kayıtlara sesi ekle": "Record audio",
    "Hareket algılama": "Motion detection",
    "Kişi algılama": "Person detection",
    "Araç algılama": "Vehicle detection",
    "Evcil hayvan algılama": "Pet detection",
    "Kurcalama algılama": "Tamper detection",
    "Otomatik takip (hareketi izle)": "Auto tracking (follow motion)",
    "Algılamada siren / ışıkla uyar": "Alert with siren / light on detection",
    "Telefona bildirim gönder": "Send notifications to phone",
    "Sireni çal": "Sound siren",
    "Sireni sustur": "Stop siren",
    "Motoru kalibre et": "Calibrate motor",
    "Kamerayı yeniden başlat": "Restart camera",
    "Kamera tam tur dönüp konumunu sıfırlayacak. Devam edilsin mi?":
        "The camera will turn a full circle and reset its position. Continue?",
    "Kamera yeniden başlatılsın mı? Yaklaşık 1 dakika görüntü gelmez.":
        "Restart the camera? There will be no video for about a minute.",

    # ------------------------------------------------------------ görünümler
    "Tümü": "All",
    '"{name}" görünümü silinemez.': 'The "{name}" view cannot be deleted.',
    "Görünüm adı boş olamaz.": "View name cannot be empty.",
    "Görünüm adı en fazla 40 karakter olabilir.": "View name can be at most 40 characters.",
    "Sütun sayısı 0 (otomatik) ile {max} arasında olmalı.": "Column count must be between 0 (automatic) and {max}.",

    # ------------------------------------------------------------ doğrulama ve genel hatalar
    "'{label}' alanı zorunlu.": "'{label}' is required.",
    "'{label}' bir sayı olmalı.": "'{label}' must be a number.",
    "'{label}' için geçersiz seçim: {value}": "Invalid choice for '{label}': {value}",
    "'{label}' için geçersiz değer: {value}": "Invalid value for '{label}': {value}",
    "'{label}' {low}-{high} arasında olmalı.": "'{label}' must be between {low} and {high}.",
    "Bilinmeyen kamera türü: {kind}": "Unknown camera type: {kind}",
    "Bilinmeyen ayar: {key}": "Unknown setting: {key}",
    "Bilinmeyen komut: {key}": "Unknown command: {key}",
    "Bilinmeyen ayar ya da değer: {key}={value}": "Unknown setting or value: {key}={value}",
    "{label} bulunamadı: {item}": "{label} not found: {item}",
    "Kamera": "Camera",
    "Görünüm": "View",
    "Kamera adı boş olamaz.": "Camera name cannot be empty.",
    "Geçersiz kayıt aralığı.": "Invalid recording range.",
    "Giriş yapmanız gerekiyor.": "You need to log in.",
    "Şifre yanlış.": "Wrong password.",
    "Çok fazla yanlış deneme. {wait} saniye sonra tekrar deneyin.": "Too many wrong attempts. Try again in {wait} seconds.",
    "bilinmeyen hata": "unknown error",
    "Bu kameranın ayar paneli yok (Tapo kameralarda TP-Link şifresi gerekir).":
        "This camera has no settings panel (Tapo cameras need the TP-Link password).",
    "Bu kameranın kendi kayıtlarına erişilemiyor (Tapo kameralarda TP-Link şifresi gerekir).":
        "This camera's own recordings are not accessible (Tapo cameras need the TP-Link password).",
    "Canlı görüntü sunucusu (go2rtc) cevap vermiyor.": "The live video server (go2rtc) is not responding.",

    # ------------------------------------------------------------ bağlantı testleri
    "{host}:{port} erişilebilir.": "{host}:{port} is reachable.",
    "{host}:{port} adresine bağlanılamadı (cihaz kapalı, IP değişmiş ya da port kapalı).":
        "Could not connect to {host}:{port} (device off, IP changed or port closed).",
    "{host} adresindeki kameraya ulaşılamıyor (kapalı ya da IP değişmiş).":
        "Cannot reach the camera at {host} (off or IP changed).",
    "TP-Link şifresi doğru, kameraya bağlanıldı.": "TP-Link password is correct, connected to the camera.",
    "RTSP portu açık.": "RTSP port is open.",
    "Kamera Hesabı girilmiş ama RTSP portu kapalı: uygulamada Kamera Hesabının açık olduğundan emin olun.":
        "A Camera Account was entered but the RTSP port is closed: make sure the Camera Account is enabled in the app.",
    "TP-Link hesap şifresini (ya da Kamera Hesabı kullanıcı adı ve şifresini) girin.":
        "Enter the TP-Link account password (or the Camera Account username and password).",
    "model": "model",
    "ad": "name",
    "firmware": "firmware",
    "üretici": "manufacturer",

    # ------------------------------------------------------------ Tapo
    "Kamera bu TP-Link şifresini tanımıyor. Şifre doğruysa: Tapo uygulamasında Ben > Üçüncü Taraf Hizmetleri > "
    "Üçüncü Taraf Uyumluluğu (Third-Party Compatibility) ayarını açın; kapalıyken kamera uygulama dışından "
    "gelen girişleri reddeder. Ayrıca kamera, sahibi olan TP-Link hesabının güncel şifresini kullanır "
    "(şifre yeni değiştiyse uygulamada kamerayı bir kez açın).":
        "The camera does not accept this TP-Link password. If the password is correct: enable Me > Third-Party "
        "Services > Third-Party Compatibility in the Tapo app; while it is off the camera rejects logins from "
        "outside the app. The camera also uses the current password of the TP-Link account that owns it (if the "
        "password changed recently, open the camera once in the app).",
    "Çok fazla hatalı deneme: kamera girişi geçici olarak kilitledi. {wait} tekrar deneyin; "
    "o zamana kadar panel bu kameraya giriş denemez.":
        "Too many failed attempts: the camera has temporarily locked logins. Try again {wait}; until then the "
        "panel will not try to log in to this camera.",
    "{minutes} dakika sonra (saat {time})": "in {minutes} minutes (at {time})",
    "yaklaşık 30 dakika sonra": "in about 30 minutes",
    "Kameraya ulaşılamadı{host}: kamera kapalı ya da IP adresi değişmiş olabilir.":
        "Could not reach the camera{host}: it may be off or its IP address may have changed.",
    "Kamera isteği reddetti: {message}": "The camera rejected the request: {message}",
    "pytapo kurulu değil: pip install pytapo": "pytapo is not installed: pip install pytapo",
    "Bu kamera '{label}' ayarını desteklemiyor.": "This camera does not support the '{label}' setting.",
    "Bu kamera '{label}' komutunu desteklemiyor; düğme kaldırıldı.":
        "This camera does not support the '{label}' command; the button was removed.",
    "Bu kayıt hâlâ sürüyor; bir dakika sonra tekrar deneyin.": "This recording is still in progress; try again in a minute.",
    "Kayıt indirilemedi (kamera veri göndermedi).": "The recording could not be downloaded (the camera sent no data).",
    "Kayıt izlemek için ffmpeg gerekli. scripts\\install-tools.ps1 ile kurun.":
        "ffmpeg is required to play recordings. Install it with scripts\\install-tools.ps1.",
    "Kayıt izlemek için ffmpeg gerekli. Paneli start.bat ile açın (kendisi kurar).":
        "ffmpeg is required to play recordings. Start the panel with start.bat (it installs it).",
    "Kayıt dönüştürülemedi: {detail}": "The recording could not be converted: {detail}",

    # ------------------------------------------------------------ ONVIF
    "ONVIF bağlantısı tamam. Desteklenenler: {found}.": "ONVIF connection OK. Supported: {found}.",
    "görüntü": "video",
    "döndürme": "pan/tilt",
    "görüntü ayarları": "image settings",
    "yok": "none",
    "Kameraya ONVIF ile bağlanılamadı: {error}": "Could not connect to the camera over ONVIF: {error}",
    "ONVIF: kullanıcı adı ya da şifre yanlış.": "ONVIF: wrong username or password.",
    "ONVIF: {host}:{port} adresine ulaşılamadı ({error}).": "ONVIF: could not reach {host}:{port} ({error}).",
    "ONVIF: kameranın cevabı anlaşılamadı (port yanlış olabilir).":
        "ONVIF: the camera's answer could not be understood (the port may be wrong).",
    "ONVIF: kamera bu işlemi desteklemiyor ({reason}).": "ONVIF: the camera does not support this operation ({reason}).",
    "ONVIF: kamera isteği reddetti ({reason}).": "ONVIF: the camera rejected the request ({reason}).",
    "ONVIF: kamera {service} servisini desteklemiyor.": "ONVIF: the camera does not support the {service} service.",
    "ONVIF: kamera yayın adresini vermedi.": "ONVIF: the camera did not provide a stream address.",
    "ONVIF: kamerada görüntü profili bulunamadı.": "ONVIF: no video profile found on the camera.",
    "Bu kamera döndürülemiyor.": "This camera cannot pan/tilt.",

    # ------------------------------------------------------------ komut satırı ve açılış
    "Kamera Paneli: http://{host}:{port}": "Camera Panel: http://{host}:{port}",
    # bildirim alanı simgesi
    "Kamera Paneli": "Camera Panel",
    "Kamera Paneli: açılıyor…": "Camera Panel: starting…",
    "Kamera Paneli: çalışıyor": "Camera Panel: running",
    "Kamera Paneli: yeniden başlatılıyor…": "Camera Panel: restarting…",
    "Kamera Paneli: durdu, yeniden başlatılıyor…": "Camera Panel: stopped, restarting…",
    "Panel beklenmedik şekilde kapandı; yeniden başlatılıyor. Ayrıntılar log dosyasında.":
        "The panel stopped unexpectedly and is restarting. See the log file for details.",
    "Paneli aç": "Open panel",
    "Yeniden başlat": "Restart",
    "Log dosyaları": "Log files",
    "Paneli kapat": "Quit panel",
    "Kamera Paneli: arka planda çalışıyor": "Camera Panel: running in the background",
    "Kamera Paneli: arka plandaki panel yanıt vermiyor": "Camera Panel: the background panel is not answering",
    "Diğer cihazlar panele bağlanamaz: güvenlik duvarı bu portu geçirmiyor. "
    "Simgeye sağ tıklayıp \"Ağ erişimine izin ver\"i seçin.":
        "Other devices cannot reach the panel: Windows Firewall does not allow this port. "
        "Right-click the icon and choose \"Allow network access\".",
    "Ağ erişimine izin ver": "Allow network access",
    "Arka plandaki panele ulaşılamadı.": "Could not reach the background panel.",
    "Bu işlem yalnızca paneli çalıştıran bilgisayardaki simgeden yapılabilir.":
        "This can only be done from the tray icon on the computer that runs the panel.",
    "Panel için yeni şifre belirleyin (en az 8 karakter). Yazarken ekranda görünmez.":
        "Choose a new password for the panel (at least 8 characters). It is not shown while you type.",
    "Şifre: ": "Password: ",
    "Şifre (tekrar): ": "Password (again): ",
    "Şifre en az 8 karakter olmalı.": "The password must be at least 8 characters.",
    "Şifreler aynı değil.": "The passwords do not match.",
    "Panel şifresi tanımlı değil.": "No panel password is set.",
    "Şifre yalnızca panelin çalıştığı bilgisayardan sıfırlanabilir.":
        "The password can only be reset on the computer the panel runs on.",
    "Şifre kaydedildi ({path}). Değişikliğin geçmesi için paneli yeniden başlatın; açık bütün oturumlar kapanır.":
        "Password saved ({path}). Restart the panel for it to take effect; all open sessions will be logged out.",
    "Panel şifresi kaldırıldı. Panel artık şifresiz açılır (yeniden başlatınca).":
        "Panel password removed. The panel opens without a password (after a restart).",
    # ayarlar ekranı
    "UYARI: Panel ağdaki diğer cihazlara açık ama şifre tanımlı değil. Ayarlar'dan şifre koyun.":
        "WARNING: The panel is open to other devices on the network but has no password. Set one in Settings.",
    "Panel şifresi yokken ayarlar yalnızca panelin çalıştığı bilgisayardan değiştirilebilir.":
        "Without a panel password, settings can only be changed on the computer running the panel.",
    "Mevcut şifre yanlış.": "The current password is wrong.",
    "Şifre kaydedildi. Diğer cihazlardaki oturumlar kapandı.": "Password saved. Sessions on other devices were signed out.",
    "Panel ev ağına açıkken şifre kaldırılamaz. Önce diğer cihazlardan erişimi kapatın.":
        "The password cannot be removed while the panel is open to the home network. Turn off access from other devices first.",
    "Panel şifresi kaldırıldı.": "Panel password removed.",
    "Diğer cihazlardan erişim için önce panel şifresi belirleyin.":
        "Set a panel password first to allow access from other devices.",
    "{port} portunu canlı görüntü sunucusu kullanıyor; başka bir port seçin.":
        "Port {port} is used by the live video server; choose another port.",
    "{port} portu başka bir program tarafından kullanılıyor.": "Port {port} is used by another program.",
    "Bilinmeyen otomatik başlatma seçeneği.": "Unknown autostart option.",
    "Bu seçenek yönetici onayı ister; panelin çalıştığı bilgisayardan açın.":
        "This option needs administrator approval; turn it on from the computer running the panel.",
    "Otomatik başlatma yalnızca Windows'ta ayarlanabilir.": "Autostart can only be set up on Windows.",
    "Bu ayar için bilgisayarda yönetici onayı gerekir; panelin çalıştığı bilgisayarda oturum açıkken değiştirin.":
        "This setting needs administrator approval; change it while signed in on the computer running the panel.",
    "Başlangıç kısayolu oluşturulamadı.": "Could not create the startup shortcut.",
    "Yönetici onayı verilmedi; değişiklik yapılmadı.": "Administrator approval was not given; nothing was changed.",
    "Yönetici onayı istenemedi.": "Could not ask for administrator approval.",
    "İşlem zamanında bitmedi.": "The operation did not finish in time.",
    "İşlem başarısız oldu (çıkış kodu {code}).": "The operation failed (exit code {code}).",
    "Kamera kullanıcı adı/şifreyi kabul etmedi. Düzenle'den bilgileri kontrol edin.":
        "The camera did not accept the username/password. Check the details under Edit.",
}
