# PROJE HAFIZASI — Media Viewer
Son güncelleme: 2026-12-28 | PC Sürüm: v1.6.2 | Android Sürüm: v1.6.3 (versionCode 29) | Branch: main

## 1. Amaç
Windows, Linux ve Android (mobil + TV Box) için tek çatı altında fotoğraf, animasyon, video, ses ve IPTV/RTSP/M3U yayınlarını görüntüleyen hızlı ve taşınabilir medya uygulaması. Geliştirici: Erol Dizdar (https://www.eroldizdar.tr). Lisans: MIT.

## 2. Teknoloji ve Çalıştırma
- Masaüstü: Python 3.10+, PySide6 (Qt6 + QtMultimedia FFmpeg backend), Pillow, `pillow-jxl-plugin`, `pillow-heif`, `rawpy`, OpenCV, NumPy, `imageio-ffmpeg`, `send2trash`.
- Android: Kotlin, Jetpack Compose, Material 3, Media3 (ExoPlayer + Jellyfin FFmpeg ses çözücü), Coil (`coil-gif`, `coil-video`, `coil-svg`, özel `TiffDecoder`), AdMob.
- Masaüstü çalıştır: `python main.py` veya `python main.py <dosya>`
- Release derle (Win + Android): `python build_app.py --all`
- Linux derle/kur: `chmod +x linux/*.sh && ./linux/build_linux.sh && ./linux/install.sh`
- Android test/derle: `cd android && .\gradlew.bat testDebugUnitTest assembleDebug`

## 3. Dosya Haritası
| Dosya / Klasör | Görevi |
|---|---|
| `main.py` | Masaüstü giriş, platform HW accel (`d3d11va`/`vaapi`/`videotoolbox`), Windows Open With sync |
| `app/image_loader.py` | Merkezi çözücü: SVG → RAW (`rawpy`) → Pillow (JXL/HEIC/AVIF/GIF/WebP/APNG/TIFF/EXIF) → Qt → OpenCV |
| `app/image_viewer.py` | Zoom/pan/döndürme/kırpma + animasyon & çok sayfalı TIFF oynatma çubuğu |
| `app/video_player.py` | Video/IPTV oynatma, `_AudioOverlay` kartı, `_FFmpegFallbackWorker`, kayıt, trim |
| `app/file_manager.py` | Genişletilmiş uzantı listeleri, dizin gezinme, TR/EN dosya filtresi |
| `app/main_window.py` | Ana pencere, kısayollar (`Space`, `,`, `.`), mod/dil/güncelleme yönetimi |
| `app/localization.py` | TR/EN yerelleştirme (Windows API + POSIX env algılama, 202 anahtar) |
| `app/updater.py` | GitHub Releases güncelleme kontrolü (Win `.exe` self-update, Linux paket seçimi) |
| `MediaViewer*.spec` | PyInstaller Windows onefile, onedir ve Linux spec dosyaları |
| `installer/MediaViewer.iss` | Inno Setup 6 Windows kurulum betiği (`SupportedTypes` kayıtları dahil) |
| `linux/` | `mediaviewer.desktop`, `build_linux.sh` (`.tar.gz`/`.deb`), `install.sh` |
| `android/.../util/TiffDecoder.kt` | Saf Kotlin baseline TIFF çözücü (uncompressed/PackBits/LZW, 8/16-bit, CMYK, LE/BE) |
| `android/.../data/MediaRepository.kt` | MediaStore + `MediaStore.Files` ek tarama, `IS_PENDING`/`IS_TRASHED`/`.thumbnails`/okunabilirlik filtresi |
| `android/.../ui/dialogs/FileBrowserDialog.kt` | Dahili dosya gezgini + yüklü dosya yöneticisi seçici (`OPEN_DOCUMENT`/`GET_CONTENT`) |
| `.github/workflows/build-linux.yml` | GitHub Actions Ubuntu derlemesi (`.tar.gz` / `.deb`, `v*` tag push) |
| `version.json` | GitHub release ve indirme bağlantısı metadatası |

## 4. Alınan Kritik Kararlar
- Animasyonlar `QImage` yerine `app/image_loader.py` üzerinden `LoadedImage` kare listesi + `QTimer` ile oynatılıyor — zoom, pan, döndürme, renk ayarı ve kırpmayla tam uyum için.
- Pillow multi-page TIFF'lerde `is_animated=True` döndürdüğü için `MULTIPAGE_FORMATS = {"TIFF", "ICO"}` her zaman sayfa modu (`is_multipage=True`) olarak ayrılıyor.
- Ses dosyalarında `_AudioOverlay` üzerinde `WA_TransparentForMouseEvents=True` ayarlı ve `_can_auto_hide()` `False` dönüyor — sağ tık/çift tık çalışıyor, kontroller gizlenmiyor.
- `pillow-jxl-plugin` 1.3.8 okuma/statik yazmayı destekliyor, `SAVE_ALL` animasyonlu JXL yazmayı desteklemiyor.
- Android `TiffDecoder` harici NDK bağımlılığı olmadan saf Kotlin yazıldı; 64 MB bellek / 8192 px sınır ve `options.size` ölçekleme içeriyor.

## 5. Mevcut Durum
- Tamamlanan: Android `v1.6.3` (`android-v1.6.3` etiketi) — galeri ekranında `HorizontalPager` ile parmakla sağa/sola kaydırarak sekme geçişi ve `FilterTabBar` çift yönlü senkronizasyonu (`settledPage`, çoklu seçimde kaydırma kilitli). PC/masaüstü `v1.6.2` olarak korundu. Önceki: `v1.6.2` (dahili dosya gezgini, siyah galeri görseli düzeltmesi), `v1.6.1` (kapsamlı hata ayıklama), Linux CI (`v*` tag).
- Yarım kalan: Yok.

## 6. Bilinen Sorunlar ve Yapılacaklar
- [ ] Native Linux makinede `linux/build_linux.sh` ve çalışma zamanı testi (`vaapi`/`xdg-open`).
- [ ] Android `TiffDecoder` yalnızca baseline strip TIFF destekliyor (tiled / JPEG-in-TIFF desteklenmiyor).
- [ ] `VideoPlayer.retranslate_ui()` şu an yalnızca `_audio_overlay` metnini güncelliyor; diğer eski sabit Türkçe etiketler istenirse taşınabilir.

## 7. Dikkat Edilecek Kurallar
- `PROJE_HAFIZASI.md` içinde asla keystore şifresi, API anahtarı veya token yazılmaz.
- GitHub'da yayınlama yalnızca kullanıcı açıkça isterse yapılır; yayın harici ara düzenlemelerde sürüm artırılmaz.
- `linux/` altındaki tüm `.sh` ve `.desktop` dosyaları LF satır sonu ile korunmalı.
- Yalnızca Android sürümü yayınlanırken `android-vX.Y.Z` etiketi ve `--latest=false` kullanılır; böylece `v*` tetiklemeli Linux CI çalışmaz ve PC `/releases/latest` etkilenmez.
- UI metinlerinde yalnızca `TR` / `EN` etiketleri kullanılır (bayrak emojisi, `GB`/`UK`/`US` yok).
