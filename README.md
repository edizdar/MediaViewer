# Media Viewer

[![GitHub Release](https://img.shields.io/github/v/release/edizdar/MediaViewer?color=3b82f6&logo=github)](https://github.com/edizdar/MediaViewer/releases/latest)
[![Platform - Windows](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078d4?logo=windows)](https://github.com/edizdar/MediaViewer/releases/latest/download/MediaViewer.exe)
[![Platform - Linux](https://img.shields.io/badge/Platform-Linux%20x86__64-fcc624?logo=linux&logoColor=black)](#linux-kurulum--build)
[![Platform - Android](https://img.shields.io/badge/Platform-Android%208.0+-3DDC84?logo=android)](https://github.com/edizdar/MediaViewer/releases/download/android-v1.6.3/MediaViewer.apk)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Version](https://img.shields.io/badge/PC-v1.6.3-blue)](https://github.com/edizdar/MediaViewer/releases/tag/v1.6.3)
[![Android Version](https://img.shields.io/badge/Android-v1.6.3-3DDC84)](https://github.com/edizdar/MediaViewer/releases/tag/android-v1.6.3)
[![Website](https://img.shields.io/badge/Official%20Website-eroldizdar.tr-blue)](https://www.eroldizdar.tr/p/mediaviewer.html)

**Media Viewer**, Windows, Linux ve Android için geliştirilmiş; fotoğraflarınızı, animasyonlarınızı, videolarınızı ve ses dosyalarınızı tek bir çatı altında açıp oynatabileceğiniz modern, sade, hızlı ve taşınabilir bir medya görüntüleyicisidir.

A fast, lightweight, and modern photo, animation, video, and audio viewer for Windows, Linux, and Android.

---

## 📥 İndir / Download

- **Windows Kurulum Paketi (Önerilen / Recommended — Hızlı Açılış):** [MediaViewer_Setup.exe](https://github.com/edizdar/MediaViewer/releases/latest/download/MediaViewer_Setup.exe)
- **Windows Taşınabilir / Portable (.exe):** [MediaViewer.exe](https://github.com/edizdar/MediaViewer/releases/latest/download/MediaViewer.exe)
- **Android Mobil / TV (.apk):** [MediaViewer.apk](https://github.com/edizdar/MediaViewer/releases/download/android-v1.6.3/MediaViewer.apk) (v1.6.3)
- **Resmi Web Sitesi / Official Webpage:** [eroldizdar.tr/p/mediaviewer.html](https://www.eroldizdar.tr/p/mediaviewer.html)

---

## ✨ Özellikler / Key Features

### Türkçe (TR)
- 🖼️ **Geniş Fotoğraf & Animasyon Desteği:** JPG, PNG, APNG, GIF (oynat/duraklat, kare ileri/geri, hız kontrolü), WebP, JXL (JPEG XL), TIFF/TIF (8/16/32-bit, CMYK, çok sayfalı), HEIC/HEIF, AVIF, SVG, BMP, ICO, JP2, PSD, TGA, QOI ve kamera RAW (CR2, NEF, ARW, DNG, ORF, RW2, PEF, SRW, RAF).
- 🎬 **Video & Ses Formatları:** MP4, MKV, MOV, AVI, WebM, 3GP/3GPP/3G2, WMV, FLV, TS/MTS, OGV ve M4A, OGG, OPUS, MP3, FLAC, WAV, AAC, WMA, AMR, ALAC, AIFF. Ses dosyaları için özel albüm kapağı/parça bilgi kartı ve uyumsuz kodeklerde otomatik FFmpeg yedek dönüştürme.
- 🐧 **Linux Desteği:** VAAPI/VDPAU/CUDA donanım hızlandırma, `xdg-open`, `.desktop` dosya ilişkilendirmeleri ve `linux/build_linux.sh` / `linux/install.sh` betikleriyle kurulum.
- 📺 **Android TV Box & Kumanda (D-pad) Desteği:** TV kumandasıyla galeri ve görüntüleyici arasında tam odak gezinmesi, uzun basma (OK basılı tutma / Menü tuşu) ile hızlı silme ve dosya işlemleri menüsü.
- 📺 **Canlı Ağ Akışları & IPTV (`Ctrl + U`):** RTSP IP güvenlik kameraları, HLS (.m3u8) canlı yayınları ve M3U listelerini açma. 'Birlikte Aç' ile M3U açıldığında tüm kanallar listelenir.
- 🔴 **Canlı Yayını Kaydetme (`Ctrl + R`):** RTSP ve IPTV yayınlarını doğrudan sıfır kayıpla MP4, TS veya MKV video dosyası olarak bilgisayara kaydetme.
- 🎨 **Çalışma Modları:** Basit Mod (yalnızca medya izleme, sade arayüz) veya Gelişmiş Mod (tüm düzenleme araçları aktif).
- 🖥️ **Sıfır Dikkat Dağıtıcı Tam Ekran:** Tam ekranda butonlar tamamen gizlidir. Fare sadece sağ üst köşeye (`✕ Çıkış`) veya kenarlara (`❮ ❯`) gittiğinde görünür.
- 🔍 **Merkez Odaklı Akıllı Zoom:** Ekran merkezinden simetrik yakınlaştırma/uzaklaştırma. Küçüldüğünde asla kenarda veya solda kalmaz, daima tam ortadadır.
- 🎬 **Videolarda Zoom & Klavye Gezinmesi:** Oynatılan videoyu fare tekerleğiyle yakınlaştırın ve görünmeyen yerleri yön tuşlarıyla (`← → ↑ ↓`) kaydırarak inceleyin.
- ✨ **Akıllı Video Kalite İyileştirme (`E`):** Tek tuşla canlı sahne parlaklık analizi, solgun renkleri canlandırma, çamurlu siyahları derinleştirme ve gölge detaylarını kurtarma. Bulanık veya kumlu videoları FFmpeg `unsharp` ve `hqdn3d` ile iyileştirerek kaydetme.
- ✂️ **Hassas Video Kırpma ve Alan Kesme (`T` / `C`):** Kayıpsız hızlı kesme, milisaniye hassasiyetli In/Out işaretçileri ve video alanını serbest veya sabit oranlarda (16:9, 9:16 dikey vb.) kırpma.
- 🛠️ **Akıllı Çözücü & Siyah Ekran Koruması:** HEVC/H.265 gibi eksik codec durumlarında uyarı bildirimi ve dahili FFmpeg ile tek tıkla standart MP4 formatına dönüştürme.
- 🎨 **Dahili Işık / Renk Ayarları (`Ctrl + J`):** Karanlık fotoğrafları ve videoları tek tıkla aydınlatmak için Parlaklık, Kontrast ve Gamma ayarları.
- 📋 **Özel Oynatma Listeleri (`Ctrl + L`):** Medyaları sıraya dizin, standart `.m3u8` veya `.mvpl` olarak kaydedin ve açın.
- ✨ **Fotoğraf Stüdyosu Düzenleyici (`Ctrl + E`):** Kırpma/döndürme/çevirme, pozlama/kontrast/doygunluk/sıcaklık/netlik ayarları, 8 renk filtresi, serbest çizim/metin/ok/kutu işaretleme, yeniden boyutlandırma ve tek tıkla arka plan kaldırma.
- ⚡ **Hızlı Kurulum & Taşınabilir (Setup & Portable):** `<1 sn` soğuk açılışlı Windows kurulum paketi (`MediaViewer_Setup.exe`) ve kurulum gerektirmeyen tek dosya `.exe`.

### English (EN)
- 🖼️ **Wide Image & Animation Support:** JPG, PNG, APNG, animated GIF (play/pause, frame step, speed control), animated WebP, JXL (JPEG XL), TIFF/TIF (8/16/32-bit, CMYK, multi-page), HEIC/HEIF, AVIF, SVG, BMP, ICO, JP2, PSD, TGA, QOI, and camera RAW (CR2, NEF, ARW, DNG, ORF, RW2, PEF, SRW, RAF).
- 🎬 **Video & Audio Formats:** MP4, MKV, MOV, AVI, WebM, 3GP/3GPP/3G2, WMV, FLV, TS/MTS, OGV, and M4A, OGG, OPUS, MP3, FLAC, WAV, AAC, WMA, AMR, ALAC, AIFF. Dedicated audio overlay card with metadata/cover art and automatic FFmpeg fallback transcoding for incompatible codecs.
- 🐧 **Linux Support:** VAAPI/VDPAU/CUDA hardware decoding, `xdg-open`, `.desktop` MIME associations, and `linux/build_linux.sh` / `linux/install.sh` scripts.
- 📺 **Android TV Box & Remote (D-pad) Support:** Full remote focus navigation across gallery and viewer toolbars, plus long-press (OK hold / Menu key) quick delete and file actions menu.
- 📺 **Live Network Streams & IPTV (`Ctrl + U`):** Play RTSP IP cameras, HLS (.m3u8), and M3U playlists with Low-Latency and Balanced buffer modes.
- 🔴 **Live Stream Recording (`Ctrl + R`):** Capture and record live RTSP and M3U streams directly into lossless MP4, TS, or MKV videos.
- 🎨 **Operating Modes:** Switch between Simple Mode (minimalist viewing) and Advanced Mode (full editing toolkit).
- 🖥️ **Distraction-Free Fullscreen:** Pure borderless view. Controls only pop up when hovering specific corner/edges (`✕ Exit`, `❮ ❯` Nav).
- 🔍 **Center-Focused Smooth Zoom:** Symmetrical zooming from screen center. Never drifts off-center when shrinking.
- 🎬 **Video Zoom & Arrow Key Pan:** Zoom into playing videos and navigate hidden areas using arrow keys (`← → ↑ ↓`).
- 🎨 **Real-Time Color Correction (`Ctrl + J`):** Rescue dark or underexposed photos with Brightness, Contrast, and Gamma sliders.
- 📋 **Custom Playlists (`Ctrl + L`):** Create, save, and export standard `#EXTM3U` and `.mvpl` sequential playlists.
- ✨ **Photo Studio Editor (`Ctrl + E`):** Crop/rotate/flip, exposure/contrast/saturation/temperature/sharpness adjustments, 8 color filters, freehand/text/arrow/box markup, resize, and one-click background removal.
- ⚡ **Fast Installer & Portable:** `<1s` cold launch Windows installer (`MediaViewer_Setup.exe`) plus zero-install portable `.exe`.

---

## ⌨️ Kısayollar / Keyboard Shortcuts

| Kısayol / Shortcut | İşlev (TR) | Function (EN) |
| :--- | :--- | :--- |
| **`Alt + M` / `F10`** | Ana Menü | Main Menu |
| **`Ctrl + O`** | Dosya Aç | Open File |
| **`Ctrl + U`** | Ağ Akışı Aç (RTSP / HLS / M3U) | Open Network Stream |
| **`Ctrl + R`** | Canlı Yayını Kaydet / Durdur | Record / Stop Live Stream |
| **`Ctrl + L`** | Oynatma Listesi Paneli | Playlist Panel |
| **`←` / `→`** | Önceki / Sonraki Medya | Previous / Next Media |
| **`F11` / Çift Tık** | Tam Ekran Aç / Kapat | Toggle Fullscreen |
| **`Esc`** | Tam Ekrandan Çık | Exit Fullscreen |
| **`Space`** | Video: Oynat/Duraklat • Foto: Sonraki | Video: Play/Pause • Photo: Next |
| **`Ctrl + E`** | Fotoğraf Stüdyosu Düzenleyici | Photo Studio Editor |
| **`Ctrl + J`** | Renk Ayarları Paneli | Color Adjustments Panel |
| **`T`** | Video Kırpma / Kesme Modu | Video Trim & Cut Mode |
| **`C`** | Fotoğraf / Video Alan Kırpma | Crop Area Selection |
| **`E`** | Akıllı Kalite İyileştirme (Aç/Kapat) | Smart Video / Image Enhancement |
| **`S`** | Videodan Kare Yakala (Snapshot) | Video Frame Snapshot |
| **`[` / `]`** | Video Oynatma Hızı Azalt / Artır | Decrease / Increase Video Speed |
| **`Ctrl + +` / `Ctrl + -`** | Yakınlaştır / Uzaklaştır | Zoom In / Zoom Out |
| **`Ctrl + 0`** | Orijinal Boyut (%100) | Original Size (100%) |
| **`Ctrl + F`** | Pencereye Sığdır | Fit to Window |
| **`R` / `Shift + R`** | Sağa / Sola 90° Döndür | Rotate 90° Clockwise / CCW |
| **`Delete`** | Çöp Kutusuna Gönder | Move to Recycle Bin |
| **`F1`** | Kullanım Kılavuzu & Yardım | User Guide & Help Dialog |

---

## 💻 Sistem Gereksinimleri / System Requirements

- **İşletim Sistemi / OS:** Windows 10 / Windows 11 (64-bit)
- **Mimari / Architecture:** x64
- **Boyut / File Size:** ~53 MB
- **Teknoloji / Tech Stack:** Python 3, PySide6 (Qt 6), FFmpeg / Windows Media Foundation

---

## 📄 Lisans / License

Bu proje **MIT Lisansı** altında lisanslanmıştır. Detaylar için [LICENSE](LICENSE) dosyasına bakınız.

This project is licensed under the **MIT License**. See [LICENSE](LICENSE) for details.

---

## 👨‍💻 Geliştirici / Developer

- **Geliştirici / Developer:** Erol Dizdar
- **Web Sitesi / Website:** [https://www.eroldizdar.tr](https://www.eroldizdar.tr)
- **Proje Sayfası / Project Page:** [https://www.eroldizdar.tr/p/mediaviewer.html](https://www.eroldizdar.tr/p/mediaviewer.html)
- **GitHub:** [@edizdar](https://github.com/edizdar)

---

## Linux Kurulum / Build

```bash
chmod +x linux/build_linux.sh linux/install.sh
./linux/build_linux.sh   # Generates dist/release/*.tar.gz (and .deb if dpkg-deb exists)
./linux/install.sh       # Installs to ~/.local/share/mediaviewer with .desktop MIME associations
```
