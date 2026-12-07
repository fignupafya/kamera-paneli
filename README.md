# <img src="docs/logo.png" width="36" alt="" align="top"> Kamera Paneli

**Türkçe** · [English](README.en.md)

Evdeki IP kameraları tek bir web sayfasından izlemek ve yönetmek için yerel bir panel. Bulut yok, abonelik yok; her şey kendi bilgisayarınızda çalışır.

![Kamera ızgarası](docs/screenshots/1-izgara.png)

<sub>Ekran görüntülerindeki kamera görüntüleri gizlilik için bulanıklaştırılmıştır.</sub>

## Özellikler

- **Canlı izleme**: düşük gecikmeli (WebRTC), ızgara ya da tek kamera, tam ekran, kameralar arası ← / → ile geçiş.
- **TP-Link Tapo**: mobil uygulamadaki gibi döndürme ve kayıtlı konumlar, gece görüşü, ışık, mikrofon/hoparlör, algılama ayarları, **iki yönlü konuşma** ve **SD karttaki kayıtları izleme**.
- **ONVIF**: Hikvision, Dahua, Reolink ve çoğu IP kamera. Yayın adresi kameradan öğrenilir; döndürme, konumlar ve gündüz/gece modu desteklenir.
- **RTSP**: XMeye/NetSurveillance kayıt cihazları, Hikvision, Dahua için hazır şablonlar ya da elle yazılan adres.
- **Görünümler**: kendi kamera gruplarınızı oluşturun, sürükleyerek sıralayın, sütun sayısını seçin.
- **Kameraya sorarak çalışır**: hangi kameranın neyi desteklediği koda yazılmamıştır. Panel kameraya sorar; desteklenmeyen ayarı göstermez.
- **Telefondan da kullanılır.**
- **Türkçe ve İngilizce**: dil sağ üstten seçilir; ilk açılışta tarayıcının diline bakılır.

| Kamera sayfası ve kontroller | Kayıt izleme |
|---|---|
| ![Kontroller](docs/screenshots/2-kamera-kontroller.png) | ![Kayıtlar](docs/screenshots/3-kayit-izleme.png) |

| Görünüm düzenleme | Kamera ekleme | Telefon |
|---|---|---|
| ![Görünüm düzenleme](docs/screenshots/4-gorunum-duzenleme.png) | ![Kamera ekle](docs/screenshots/5-kamera-ekle.png) | <img src="docs/screenshots/6-telefon.png" width="200" alt="Telefon görünümü"> |

## Kurulum ve çalıştırma

Gerekenler: Windows, [Python 3.11+](https://www.python.org/downloads/).

```powershell
git clone https://github.com/fignupafya/kamera-paneli.git
cd kamera-paneli
.\start.bat
```

`start.bat` ilk açılışta gerekenleri kendisi kurar (birkaç dakika sürer) ve paneli **http://localhost:8080** adresinde açar:

| Ne | Nereye | Neden |
|---|---|---|
| Python ortamı ve paketler | `%LOCALAPPDATA%\kamera-paneli\venv` | Uygulamanın kendisi |
| [go2rtc](https://github.com/AlexxIT/go2rtc) | `%LOCALAPPDATA%\kamera-paneli\bin` | Kamera görüntüsünü tarayıcıya taşır |
| [ffmpeg](https://github.com/BtbN/FFmpeg-Builds) | `%LOCALAPPDATA%\kamera-paneli\bin` | Kamera kayıtlarını oynatılabilir videoya çevirir |
| Ayarlar (`settings.env`) ve veriler (kameralar, şifreler) | `%LOCALAPPDATA%\kamera-paneli` | Bu bilgisayara özel |

Proje klasöründe yalnızca programın kendisi durur. Ayarlar, kamera bilgileri ve programlar bu bilgisayara özel `%LOCALAPPDATA%\kamera-paneli` klasöründedir: proje klasörü Google Drive/Dropbox gibi bir yerde olsa da kamera şifreleri ve ayarlar buluta eşitlenmez, programı güncellemek ayarlara dokunmaz. Eski sürümler `.env` ve `data/` klasörünü proje klasöründe tutuyordu; panel ilk açılışta bunları yeni yerine taşır ve proje klasöründen siler.

İlk açılışta Başlat menüsüne ve masaüstüne panel simgeli bir **Kamera Paneli** kısayolu eklenir; sonraki açılışlarda onu kullanabilirsiniz. (Masaüstündeki kısayolu silerseniz yeniden eklenmez.) Projeyi güncelledikten sonra (`git pull`) bir kez `start.bat` ile açın; yeni paketler varsa o kurar.

Panel **arka planda** çalışır: pencere açık kalmaz, saatin yanında bir kamera simgesi belirir. Simgeye tıklayınca panel açılır; sağ tıklayınca **Yeniden başlat**, **Log dosyaları** ve **Paneli kapat** seçenekleri gelir. Panel beklenmedik şekilde kapanırsa simge bunu bildirir ve paneli yeniden açar. (Paneli eskisi gibi bir pencerede çalıştırmak için: `start.bat -Console`.)

### Ayarlar

Şifre, telefondan erişim, port ve otomatik başlatma panelin içinden ayarlanır: üst çubuktaki **ayar simgesine** (kaydırıcılar) tıklayın. Değişiklikler hemen uygulanır; dosya düzenlemek gerekmez.

- **Panel şifresi:** şifre koyun, değiştirin ya da kaldırın (en az 8 karakter). Şifre düz metin olarak değil, PBKDF2 özeti olarak `settings.env` dosyasına yazılır. Şifreyi değiştirmek için mevcut şifre sorulur.
- **Ağ:** "Telefondan ve diğer cihazlardan erişim" açılınca panel ev ağına açılır ve bilgisayarın adresi (ör. `http://192.168.1.20:8080`) gösterilir. Bu seçenek için şifre gerekir. Port da buradan değişir; panel kendini yeni portta yeniden başlatır ve sayfa oraya taşınır.
- **Otomatik başlatma:**
  - *Kapalı:* paneli siz açarsınız (`start.bat` ya da kısayol).
  - *Oturum açınca:* Windows'a girince saat yanındaki simgeyle arka planda başlar. Yönetici izni gerekmez.
  - *Bilgisayar açılınca:* kimse oturum açmasa da arka planda başlar (ev sunucusu için). Oturum açınca saatin yanındaki simge yine çıkar ama kendi panelini açmaz, arkadaki panele bağlanır: paneli açar, çalışıp çalışmadığını gösterir, yeniden başlatır ya da kapatır. Simgeden kapatılan panel bir sonraki açılışa dek kendiliğinden başlamaz; o zamana dek `start.bat` ya da kısayol paneli simgeyle açar. Port arka plandayken değişir ve Güvenlik Duvarı yeni portu geçirmezse simge bunu bildirir; sağ tıklayıp **Ağ erişimine izin ver** ile düzeltilir.

**Yönetici izni yalnızca gerektiği an istenir.** Panel normal kullanıcı yetkisiyle çalışır. Windows yalnızca iki işte onay ister: "bilgisayar açılınca" görevini ilk kez kurarken ve ağ erişimi için Güvenlik Duvarı'nda port açarken. Onay yalnızca o tek işlem için kullanılır, işlem bitince yetki bırakılır. Kural zaten varsa hiç sorulmaz. Güvenlik Duvarı kuralları yalnızca **özel** ağlar içindir.

Ayarları yalnızca o bilgisayardan ya da şifreyle giriş yapmış biri değiştirebilir; şifre yokken başka cihazlardan ayar değiştirilemez.

Şifre koyulunca:

- Panel açılınca giriş ekranı gelir. Giriş yapılmadan sunucu hiçbir isteğe yanıt vermez: API `401` döner, sayfalar giriş ekranına yönlenir, canlı görüntü bağlantısı kurulmaz.
- Bir cihazda bir kez giriş yapınca **Çıkış**'a basana dek açık kalır (tarayıcı kapansa da). Şifre değişince bütün cihazlarda oturum kapanır.
- Art arda yanlış denemelerde bekleme süresi katlanarak artar (30 sn, 1 dk, 2 dk … en çok 15 dk).
- Şifre değişince diğer bütün oturumlar kapanır.
- **Şifreyi unuttuysanız:** paneli **çalıştığı bilgisayarda** açın; giriş ekranında **Şifremi unuttum** çıkar ve yeni şifre belirlenir. Bu seçenek başka cihazlarda (ve Tailscale gibi bir vekil üzerinden gelen bağlantılarda) görünmez ve çalışmaz. O bilgisayarı kullanan biri ayar dosyasını zaten değiştirebileceği için bu ek bir yetki vermez.

<img src="docs/screenshots/7-giris.png" width="640" alt="Giriş ekranı">

#### Diğer

- **Kaldırmak:** `uninstall.bat` panelin Windows'a eklediği her şeyi siler: "bilgisayar açılınca" görevi, Güvenlik Duvarı kuralları, kısayollar. Bir kez yönetici onayı ister. Kameralarınız ve ayarlarınız kalır; her şeyi silmek için ardından proje klasörünü ve `%LOCALAPPDATA%\kamera-paneli` klasörünü silin.
- Kayıtlar (log): `%LOCALAPPDATA%\kamera-paneli\logs`. Panelin her açılışında baştan yazılır.
- İzlenen SD kart kayıtları önbellekte en çok 5 GB yer kaplar, eskiler silinir (`settings.env` içinde `RECORDING_CACHE_MAX_GB`).
- "Bilgisayar açılınca" modu için proje klasörünü Google Drive'ın sanal sürücüsü (G:) gibi oturum açılınca bağlanan bir yere değil, `C:\kamera-paneli` gibi normal bir klasöre koyun.

## Kamera ekleme

Sağ üstte **Kamera ekle**. **Bağlantıyı dene** bilgileri kaydetmeden dener ve sorun varsa ne yapılacağını söyler.

### TP-Link Tapo
- **IP adresi** ve **TP-Link hesap şifresi** (Tapo uygulamasına giriş yaptığınız hesabın şifresi) yeterli. E-posta sorulmaz: Tapo uygulaması da kameraya ev ağında `admin` kullanıcısı ve bu şifreyle bağlanır.
- Önce Tapo uygulamasında **Ben → Üçüncü Taraf Hizmetleri → Üçüncü Taraf Uyumluluğu**'nu açın (bazı sürümlerde *Tapo Lab* altında). Kapalıyken yeni firmware'li kameralar doğru şifreyi de reddeder.
- Kameraya modemden **sabit IP** vermeniz önerilir.

### ONVIF
- IP, ONVIF portu (çoğunda 80; Tapo'da 2020), kullanıcı adı ve şifre. Kameranın web arayüzünde ONVIF'in açık olması gerekebilir.

### RTSP
- **Adres şablonu**ndan cihazınızı seçin (IP, kullanıcı, şifre ve kanaldan adres kurulur) ya da RTSP adresini kendiniz yazın. Yeni şablon eklemek için `app/adapters/rtsp.py` içindeki `TEMPLATES` listesine bir satır yeter.

## Kullanım

- **Kısayollar** (kamera sayfasında): ← / → önceki/sonraki kamera, **F** tam ekran, **Esc** ızgaraya dönüş.
- **Görünümler:** **Yeni görünüm** ile grup oluşturun; **Düzenle** ile sürükleyerek ya da ◀ ▶ ile sıralayın, kamera ekleyip çıkarın, sütun sayısını seçin. "Tümü" her kamerayı içerir.
- **Kayıtlar (Tapo):** gün seçin, kayıtlar saat saat listelenir; bir kayıt bitince sıradaki oynar. Tarayıcınız bir kaydı oynatırken donarsa panel bunu fark eder ve kaydı her tarayıcıda çalışan 720p biçimde sürdürür.
- **Konuşma (Tapo):** görüntünün üzerindeki **Konuş** düğmesi. Tarayıcılar mikrofonu yalnızca güvenli bağlantıda verdiği için paneli `localhost` üzerinden açın.

## Güvenlik ve gizlilik

- Kamera bilgileri ve şifreler yalnızca bu bilgisayarda, `%LOCALAPPDATA%\kamera-paneli\data` klasöründe tutulur; proje klasöründe olmadıkları için eşitlenmez ve git'e eklenmez. Şifreler tarayıcıya hiç gönderilmez.
- İsteğe bağlı **panel şifresi** (bkz. yukarıda): giriş yapılmadan hiçbir uç yanıt vermez.
- Görüntü sunucusu (go2rtc) yalnızca bu bilgisayara açıktır; tarayıcı canlı görüntüyü panelin kendi (şifreli) adresinden alır. Böylece kamera adresleri ve şifreleri ağdan okunamaz, yalnızca panelde kayıtlı yayınlar açılabilir.
- **Kilitlenme koruması:** Tapo kameralar hatalı girişte kendini kilitler. Panel yanlış şifreyi kaydetmez, reddedilen şifreyi tekrar denemez, kameranın bildirdiği kilit süresi boyunca bağlanmaz ve şifre sonradan geçersiz olursa (yayın açıkken bile) o kameranın yayınını durdurur. Bu kural her marka için geçerlidir: canlı görüntü sunucusu "şifre yanlış" derse aynı şifre bir daha denenmez.
- **Kimse bakmıyorsa kameralara istek gitmez:** Görüntü yalnızca biri izlerken çekilir; birden fazla kişi aynı kamerayı izlese de kameraya tek bağlantı gider. Şifre kontrolü de yalnızca izlenen kameralar için, izlemeye başlarken ve izlenirken dakikada bir yapılır.
- Panel varsayılan olarak yalnızca bu bilgisayardan açılır. İnternete açmayın; dışarıdan erişim için Tailscale gibi bir VPN kullanın.

## Mimari

```
tarayıcı (web/) ──/api──▶ app/api.py ──▶ CameraService ─┬─▶ CameraRepository (JSON)
   │                                                     ├─▶ StreamServer (go2rtc)
   │                                                     └─▶ kamera türleri (app/adapters/)
   │                                                           ├─ tapo  ─▶ integrations/tapo.py (pytapo)
   │                                                           ├─ onvif ─▶ integrations/onvif.py (SOAP)
   │                                                           └─ rtsp  (şablonlar)
   └──────────── canlı görüntü (go2rtc, WebRTC/MSE) ──┘
```

| Bölüm | Görevi |
|---|---|
| `app/adapters/` | Kamera türleri: formda ne sorulur, yayın adresi nasıl kurulur, bağlantı nasıl denenir, hangi yetenekler var. |
| `app/capabilities.py` | Yayın dışı yeteneklerin ortak arayüzleri: `ControlPanel` (ayarlar, komutlar, PTZ), `RecordingSource` (kameranın kayıtları). |
| `app/integrations/` | Markaların kendi API'leri. pytapo'yu ve ONVIF'i yalnızca buradaki dosyalar tanır. |
| `app/service.py`, `app/views.py` | İş kuralları: kameralar, şifrelerin korunması, yayınların eşitlenmesi, görünümler. |
| `app/streaming.py`, `app/live_proxy.py` | go2rtc süreci (yalnızca bu bilgisayara açık) ve canlı görüntünün panel üzerinden aktarılması. |
| `app/auth.py`, `app/auth_web.py` | İsteğe bağlı panel şifresi: özet, imzalı oturum çerezi, deneme sınırı, koruma katmanı. |
| `app/media.py`, `app/recording_cache.py` | Kayıtların tarayıcıya uygun hale getirilmesi ve önbelleği. |
| `web/js/` | Arayüz modülleri; kontrol paneli sunucunun bildirdiği listeden çizilir, arayüz markayı bilmez. |
| `app/i18n.py`, `app/translations/`, `web/js/i18n*.js` | Dil desteği. Metinler kodda Türkçe yazılır; çeviriler "Türkçe metin → çeviri" sözlüklerinde durur. Sunucu mesajları API cevabı giderken (`X-Lang` başlığına göre), arayüz metinleri tarayıcıda çevrilir. |

**Yeni dil:** `app/translations/` altına bir sözlük, `web/js/` altına `i18n-<kod>.js` ekleyip `app/i18n.py` ve `web/js/i18n.js` içindeki listelere yazın. `tests/test_i18n.py` eksik çevirileri yakalar.

**Yeni marka:** `app/integrations/` altına API istemcisi, `app/adapters/` altına `CameraAdapter`'dan türeyen bir sınıf yazın ve `app/adapters/__init__.py` listesine ekleyin. Form ve kontrol paneli kendiliğinden oluşur.

## Geliştirme

```powershell
& "$env:LOCALAPPDATA\kamera-paneli\venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
& "$env:LOCALAPPDATA\kamera-paneli\venv\Scripts\python.exe" -m pytest
```

Ayarların tamamı (port, klasörler, komut satırı dili `PANEL_LANG`) `.env.example` içinde; değiştirmek için `%LOCALAPPDATA%\kamera-paneli\settings.env` olarak kopyalayın.

## Lisans

[MIT](LICENSE). Kurulumda indirilen [go2rtc](https://github.com/AlexxIT/go2rtc) (MIT) ve [FFmpeg](https://ffmpeg.org/legal.html) (GPL derlemesi) kendi lisanslarıyla dağıtılır; bu depoda yer almazlar.
