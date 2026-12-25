"""Localization and multi-language engine for Media Viewer Desktop."""

import json
from pathlib import Path
from typing import Callable, Optional

CONFIG_FILE = Path.home() / ".mediaviewer_config.json"


def detect_system_language() -> str:
    """Detect system language (Windows/Linux/macOS). Returns 'tr' if Turkish, else 'en'."""
    import os
    import sys

    # 1. Direct Windows Win32 API check via ctypes
    if sys.platform == "win32":
        try:
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            # Primary language ID is lower 10 bits: 0x1F is LANG_TURKISH
            if (lang_id & 0x3FF) == 0x1F:
                return "tr"
            return "en"
        except Exception:
            pass
    else:
        # 2. POSIX / Linux / macOS environment variables
        for env_key in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
            val = os.environ.get(env_key, "").strip().lower()
            if val:
                for part in val.split(":"):
                    first = part.strip()
                    if not first or first in ("c", "posix", "c.utf-8", "c.utf8"):
                        continue
                    if first.startswith("tr"):
                        return "tr"
                    return "en"

    # 3. Python locale fallback
    try:
        import locale
        loc_val = locale.getlocale()
        if loc_val and loc_val[0] and loc_val[0].lower().startswith("tr"):
            return "tr"
    except Exception:
        pass

    return "en"


STRINGS = {
    "tr": {
        "open_file_btn": "📁  Dosya Aç",
        "open_file_tip": "Dosya Aç (Ctrl+O)",
        "playlist_tip": "Oynatma Listesi (Ctrl+L)",
        "prev_tip": "Önceki Dosya (←)",
        "next_tip": "Sonraki Dosya (→)",
        "fullscreen_tip": "Tam Ekran (F11)",
        "help_tip": "Kullanım Kılavuzu & Yardım (F1)",
        "lang_tip": "Dili Değiştir (Otomatik / TR / EN)",
        "zoom_out_tip": "Uzaklaştır (Ctrl+-)",
        "zoom_in_tip": "Yakınlaştır (Ctrl++)",
        "fit_tip": "Pencereye Sığdır (Ctrl+F)",
        "original_tip": "Orijinal Boyut (Ctrl+0)",
        "rotate_ccw_tip": "Sola Döndür (Shift+R)",
        "rotate_cw_tip": "Sağa Döndür (R)",
        "crop_tip": "Fotoğrafı Kırp (C)",
        "upscale_tip": "Resmi HD Yap ve Büyüt (2x / 4x Smart Upscale)",
        "delete_tip": "Çöp Kutusuna Gönder (Delete)",
        "adj_tip": "Renk Ayarları (Ctrl+J)",
        "welcome_title": "Media Viewer",
        "welcome_subtitle": "Dosya açmak için Ctrl+O tuşuna basın\nveya bir dosyayı sürükleyip bırakın",
        "fs_exit_btn": "✕  Çıkış",
        "fs_exit_tip": "Tam Ekrandan Çık (Esc veya F11)",
        "open_dialog_title": "Medya Dosyası Aç",
        "delete_confirm_title": "Dosyayı Sil",
        "delete_confirm_msg": "Bu dosyayı çöp kutusuna göndermek istediğinize emin misiniz?\n\n{}",
        "file_deleted": "Dosya çöp kutusuna gönderildi",
        "delete_failed": "Dosya silinemedi:\n{}",
        "copied_clipboard": "Panoya kopyalandı",
        "error_title": "Hata",
        "file_not_found": "Dosya bulunamadı:\n{}",
        "image_load_failed": "Fotoğraf yüklenemedi:\n{}",
        "window_title": "Media Viewer",
        "no_file_open": "Açık Dosya Yok",
        "toast_lang_tr": "Dil: Türkçe (TR)",
        "toast_lang_en": "Dil: English (EN)",
        "toast_lang_auto": "Dil: Otomatik (Sistem: {})",
        "adj_panel_title": "🎨  Renk Ayarları",
        "adj_brightness": "☀  Parlaklık",
        "adj_contrast": "◑  Kontrast",
        "adj_gamma": "γ  Gamma",
        "adj_sharpness": "🔍  Netlik (Keskinlik)",
        "adj_smart_btn": "✨  Akıllı Ayarla",
        "adj_smart_tip": "İdeal kontrast, parlaklık ve gölge detayını otomatik uygular",
        "adj_reset_btn": "↺  Sıfırla",
        "adj_save_btn": "💾  Kaydet",
        "help_title": "Kullanım Kılavuzu & Yardım",
        "tab_shortcuts": "⌨️ Kısayol Tuşları & Kılavuz",
        "tab_features": "✨ Öne Çıkan Özellikler",
        "tab_faq": "❓ SSS (Sıkça Sorulan Sorular)",
        "tab_about": "ℹ️ Hakkında",
        "check_updates": "🔄  Güncellemeleri Denetle",
        "checking_updates": "Denetleniyor...",
        "update_already_latest": "Tebrikler! Zaten en güncel sürümü (v{}) kullanıyorsunuz.",
        "update_failed": "Güncelleme sunucusuna bağlanılamadı.\nLütfen internet bağlantınızı kontrol edip tekrar deneyin.",
        "close_btn": "Kapat",
        "update_banner_msg": "🎉  <b>Media Viewer {} yayınlandı!</b>  (Mevcut: v{})",
        "update_banner_details": "📋 Yenilikleri Gör",
        "update_banner_download": "📥 Hemen İndir",
        "update_dialog_title": "Yeni Sürüm Mevcut!",
        "update_dialog_header": "Yeni Bir Sürüm Yayınlandı: {}",
        "update_dialog_sub": "Mevcut Sürüm: v{}  →  <b>Yeni Sürüm: {}</b>",
        "update_dialog_notes": "<b>Yenilikler ve İyileştirmeler:</b>",
        "update_dialog_later": "Daha Sonra",
        "update_dialog_dl_btn": "📥  Yeni Sürümü İndir",
        "update_dialog_install_btn": "🔄  Güncelle ve Yeniden Başlat",
        "update_dialog_cancel": "İptal",
        "update_downloading": "İndiriliyor... {:.1f} / {:.1f} MB (%{})",
        "update_downloading_unknown": "İndiriliyor... {:.1f} MB",
        "update_applying": "Güncelleme uygulanıyor, uygulama yeniden başlatılıyor...",
        "update_download_failed": "İndirme başarısız: {}",
        "update_open_browser": "🌐  Tarayıcıda İndir",
        "update_dialog_no_notes": "<i>Bu sürüm için detaylı not belirtilmemiş.</i>",
        "mode_btn_simple": "👁️ Basit",
        "mode_btn_edit": "🛠️ Gelişmiş",
        "mode_tip": "Çalışma Modunu Değiştir (Basit Görüntüleme / Gelişmiş Düzenleme)",
        "toast_mode_simple": "Basit Görüntüleme Modu aktif (Düzenleme araçları gizlendi)",
        "toast_mode_advanced": "Gelişmiş Düzenleme Modu aktif (Tüm araçlar açık)",
        "filter_all_media": "Tüm Medya Dosyaları",
        "filter_images": "Fotoğraflar",
        "filter_videos": "Videolar",
        "filter_audio": "Ses Dosyaları",
        "filter_playlists": "Oynatma Listeleri",
        "filter_all_files": "Tüm Dosyalar",
        "unsupported_format_title": "Desteklenmeyen Format",
        "unsupported_format_msg": "Bu dosya formatı desteklenmiyor:\n{}",
        "anim_play_tip": "Oynat (Space)",
        "anim_pause_tip": "Duraklat (Space)",
        "anim_prev_frame_tip": "Önceki Kare (,)",
        "anim_next_frame_tip": "Sonraki Kare (.)",
        "anim_speed_tip": "Animasyon Hızı (tıkla değiştir)",
        "page_label": "Sayfa {} / {}",
        "audio_format_label": "Ses Dosyası",
        "audio_unknown_artist": "Bilinmeyen Sanatçı",
        "converting_fallback": "⏳ Format uyumlu hale getiriliyor (FFmpeg)...",
        "fallback_failed": "Uyumlu formata dönüştürülemedi:\n{}",
        "video_error_title": "Medya Oynatma Hatası",
        "video_error_msg": "Medya oynatılamadı:\n{}",
        "update_banner_dismiss_tip": "Bildirimi Kapat",
        "update_err_create": "İndirilen dosya oluşturulamadı.",
        "update_err_too_small": "İndirilen dosya beklenenden küçük.",
        "update_err_incomplete": "İndirme eksik tamamlandı.",
        "update_err_invalid_exe": "Geçersiz Windows çalıştırılabilir dosyası.",
        "warning_title": "Uyarı",
        "info_title": "Bilgi",
        "saved_title": "Kaydedildi",
        "playlist_title": "📋  Oynatma Listesi",
        "playlist_default_name": "Yeni Liste",
        "playlist_new_btn": "📄 Yeni",
        "playlist_new_tip": "Yeni oynatma listesi",
        "playlist_open_btn": "📂 Aç",
        "playlist_open_tip": "Oynatma listesi aç",
        "playlist_save_btn": "💾 Kaydet",
        "playlist_save_tip": "Oynatma listesini kaydet",
        "playlist_add_current_btn": "+ Mevcut",
        "playlist_add_current_tip": "Görüntülenen dosya veya akışı ekle",
        "playlist_add_files_btn": "+ Dosya",
        "playlist_add_files_tip": "Dosyalar seç ve ekle",
        "playlist_remove_tip": "Seçili öğeyi kaldır",
        "playlist_move_up_tip": "Yukarı taşı",
        "playlist_move_down_tip": "Aşağı taşı",
        "playlist_clear_btn": "🗑 Temizle",
        "playlist_clear_tip": "Listeyi temizle",
        "playlist_count": "{} medya / kanal",
        "playlist_count_one": "1 medya / kanal",
        "playlist_open_dialog": "Oynatma Listesi Aç",
        "playlist_save_dialog": "Oynatma Listesini Kaydet",
        "playlist_add_files_dialog": "Dosyaları Ekle",
        "playlist_filter": "M3U Çalma Listesi (*.m3u8 *.m3u);;MediaViewer Listesi (*.mvpl);;Tüm Dosyalar (*)",
        "playlist_load_failed": "Oynatma listesi yüklenemedi:\n{}",
        "playlist_save_failed": "Oynatma listesi kaydedilemedi:\n{}",
        "stream_dialog_title": "Ağ Akışı Aç (RTSP / HLS / M3U)",
        "stream_tab_new": "Yeni Akış Aç",
        "stream_tab_saved": "Kayıtlı Akışlar",
        "stream_tab_m3u": "📂 M3U Listeleri",
        "stream_save_only_btn": "💾 Listeye Kaydet",
        "stream_save_only_tip": "Bu akışı listeye ekle/güncelle (oynatmadan kaydet)",
        "stream_cancel_btn": "İptal",
        "stream_play_btn": "▶ Oynat",
        "stream_url_label": "Akış URL Adresi (RTSP, HLS .m3u8, HTTP, M3U):",
        "stream_url_placeholder": "rtsp://, https://.../stream.m3u8 veya http://...",
        "stream_url_hint": "💡 <i>İpucu: Test etmek için 'Kayıtlı Akışlar' sekmesindeki hazır RTSP veya HLS örneklerine çift tıklayabilirsiniz.</i>",
        "stream_name_label": "Akış / Kanal Adı (İsteğe bağlı):",
        "stream_name_placeholder": "Örn: Salon Güvenlik Kamerası, Spor TV",
        "stream_buffer_label": "Ağ & Tampon Bellek Modu:",
        "stream_mode_low_latency": "⚡ Düşük Gecikme (IP Kamera / RTSP)",
        "stream_mode_balanced": "⚖️ Dengeli (IPTV / HLS / Canlı Yayın)",
        "stream_mode_low_badge": "⚡ Düşük Gecikme",
        "stream_mode_balanced_badge": "⚖️ Dengeli",
        "stream_save_checkbox": "Bu akışı kayıtlılara ekle",
        "stream_saved_label": "Kayıtlı ve Örnek Akışlar:",
        "stream_delete_btn": "🗑️ Seçileni Sil",
        "stream_edit_btn": "✏️ Düzenle",
        "stream_local_m3u_label": "Bilgisayarda Otomatik Bulunan M3U / M3U8 Dosyaları:",
        "stream_pick_m3u_btn": "📂 M3U Dosyası Seç...",
        "stream_local_m3u_hint": "💡 <i>İndirilenler, Masaüstü, Belgeler ve Videolar klasörleri otomatik taranır. Açılan listeler otomatik kaydedilir.</i>",
        "stream_local_m3u_empty": "Otomatik bulunan .m3u / .m3u8 dosyası yok — yukarıdan 'M3U Dosyası Seç...' ile ekleyebilirsiniz.",
        "stream_pick_m3u_title": "M3U / M3U8 Oynatma Listesi Seç",
        "stream_pick_m3u_filter": "M3U Oynatma Listeleri (*.m3u *.m3u8);;Tüm Dosyalar (*)",
        "stream_default_name": "Canlı Ağ Akışı",
        "stream_invalid_url": "Lütfen geçerli bir akış adresi (rtsp://, http://, https://, rtmp://, udp://) veya yerel .m3u/.m3u8 dosyası girin.",
        "stream_select_from_list": "Lütfen listeden bir akış seçin.",
        "stream_select_m3u": "Lütfen listeden bir M3U dosyası seçin.",
        "stream_select_to_edit": "Lütfen düzenlemek için listeden bir akış seçin.",
        "stream_saved_msg": "'{}' başarıyla kayıtlı akışlar listesine eklendi.",
        "stream_no_active": "Şu anda oynatılan bir canlı ağ akışı yok.",
        "stream_bookmark_title": "Akışı Kayıtlılara Ekle",
        "stream_bookmark_prompt": "Kanal / Akış Adı:",
        "m3u_read_failed": "M3U dosyası okunamadı:\n{}",
        "m3u_no_entries": "M3U oynatma listesinde geçerli akış/dosya bulunamadı.",
        "upscale_photo_only_title": "HD Büyütme",
        "upscale_photo_only_msg": "HD Akıllı Büyütme özelliği yalnızca fotoğraflarda kullanılabilir.\nLütfen bir fotoğraf açın.",
        "save_adjusted_title": "Ayarlanmış Fotoğrafı Kaydet",
        "save_cropped_title": "Kırpılan Fotoğrafı Kaydet",
        "photo_saved_msg": "Fotoğraf başarıyla kaydedildi:\n{}",
        "crop_saved_msg": "Fotoğraf başarıyla kırpıldı ve kaydedildi:\n{}",
        "photo_save_failed": "Fotoğraf kaydedilemedi!",
        "ffmpeg_missing_title": "FFmpeg Bulunamadı",
        "ffmpeg_missing_msg": "Bu video işlemi için FFmpeg bileşeni bulunamadı.\nLütfen FFmpeg'in kurulu olduğundan emin olun.",
        "invalid_filename_title": "Geçersiz Dosya Adı",
        "cannot_overwrite_source": "Orijinal dosyanın üzerine doğrudan yazılamaz.\nLütfen farklı bir dosya adı seçin.",
        "video_processing_title": "Video İşleniyor",
        "video_crop_save_title": "Kırpılan Videoyu Kaydet",
        "video_trim_save_title": "Kesilen Videoyu Kaydet",
        "video_crop_progress": "Video alanı ve süresi kırpılıyor, lütfen bekleyin...",
        "video_trim_progress": "Video kesiliyor ve kaydediliyor, lütfen bekleyin...",
        "video_done_title": "İşlem Tamamlandı",
        "video_trim_done_msg": "Video başarıyla kaydedildi:\n{}\n\nYeni videoyu şimdi açmak ister misiniz?",
        "video_process_error_title": "İşlem Hatası",
        "video_process_error_msg": "Video işlenemedi:\n{}",
        "video_transcode_save_title": "Uyumlu MP4 Olarak Kaydet",
        "video_transcode_progress": "Video standart H.264 MP4 formatına dönüştürülüyor...\nLütfen bekleyin.",
        "video_transcode_title": "Video Dönüştürülüyor",
        "video_transcode_done_title": "Dönüştürme Tamamlandı",
        "video_transcode_done_msg": "Video başarıyla standart MP4 formatına dönüştürüldü:\n{}\n\nDönüştürülen videoyu şimdi açmak ister misiniz?",
        "video_transcode_error_title": "Dönüştürme Hatası",
        "video_transcode_error_msg": "Video dönüştürülemedi:\n{}",
        "video_enhance_save_title": "İyileştirilmiş Videoyu Kaydet",
        "video_enhance_progress": "Video parazitleri temizleniyor, kenarlar netleştiriliyor ve renkler canlandırılıyor...\nLütfen bekleyin.",
        "video_enhance_title": "Video İyileştiriliyor",
        "video_enhance_done_msg": "Video kalitesi başarıyla artırıldı ve kaydedildi:\n{}\n\nİyileştirilmiş videoyu şimdi açmak ister misiniz?",
        "video_enhance_error_msg": "Video iyileştirilemedi:\n{}",
        "video_busy_msg": "Başka bir video işlemi zaten devam ediyor.",
    },
    "en": {
        "open_file_btn": "📁  Open File",
        "open_file_tip": "Open File (Ctrl+O)",
        "playlist_tip": "Playlist (Ctrl+L)",
        "prev_tip": "Previous File (←)",
        "next_tip": "Next File (→)",
        "fullscreen_tip": "Fullscreen (F11)",
        "help_tip": "User Guide & Help (F1)",
        "lang_tip": "Switch Language (Auto / TR / EN)",
        "zoom_out_tip": "Zoom Out (Ctrl+-)",
        "zoom_in_tip": "Zoom In (Ctrl++)",
        "fit_tip": "Fit to Window (Ctrl+F)",
        "original_tip": "Original Size (Ctrl+0)",
        "rotate_ccw_tip": "Rotate CCW (Shift+R)",
        "rotate_cw_tip": "Rotate CW (R)",
        "crop_tip": "Crop Photo (C)",
        "upscale_tip": "Smart HD Upscale (2x / 4x)",
        "delete_tip": "Move to Recycle Bin (Delete)",
        "adj_tip": "Color Adjustments (Ctrl+J)",
        "welcome_title": "Media Viewer",
        "welcome_subtitle": "Press Ctrl+O to open a file\nor drag & drop a file here",
        "fs_exit_btn": "✕  Exit",
        "fs_exit_tip": "Exit Fullscreen (Esc or F11)",
        "open_dialog_title": "Open Media File",
        "delete_confirm_title": "Delete File",
        "delete_confirm_msg": "Are you sure you want to move this file to the recycle bin?\n\n{}",
        "file_deleted": "File moved to recycle bin",
        "delete_failed": "Failed to delete file:\n{}",
        "copied_clipboard": "Copied to clipboard",
        "error_title": "Error",
        "file_not_found": "File not found:\n{}",
        "image_load_failed": "Failed to load image:\n{}",
        "window_title": "Media Viewer",
        "no_file_open": "No File Open",
        "toast_lang_tr": "Language: Turkish (TR)",
        "toast_lang_en": "Language: English (EN)",
        "toast_lang_auto": "Language: Auto (System: {})",
        "adj_panel_title": "🎨  Color Adjustments",
        "adj_brightness": "☀  Brightness",
        "adj_contrast": "◑  Contrast",
        "adj_gamma": "γ  Gamma",
        "adj_sharpness": "🔍  Sharpness",
        "adj_smart_btn": "✨  Smart Enhance",
        "adj_smart_tip": "Automatically applies optimal contrast, brightness, and shadow detail",
        "adj_reset_btn": "↺  Reset",
        "adj_save_btn": "💾  Save",
        "help_title": "User Guide & Help",
        "tab_shortcuts": "⌨️ Shortcuts & Guide",
        "tab_features": "✨ Highlights & Features",
        "tab_faq": "❓ FAQ",
        "tab_about": "ℹ️ About",
        "check_updates": "🔄  Check for Updates",
        "checking_updates": "Checking...",
        "update_already_latest": "Congratulations! You are already using the latest version (v{}).",
        "update_failed": "Could not connect to the update server.\nPlease check your internet connection and try again.",
        "close_btn": "Close",
        "update_banner_msg": "🎉  <b>Media Viewer {} is available!</b>  (Current: v{})",
        "update_banner_details": "📋 View Details",
        "update_banner_download": "📥 Download Now",
        "update_dialog_title": "New Version Available!",
        "update_dialog_header": "A New Version Has Been Released: {}",
        "update_dialog_sub": "Current Version: v{}  →  <b>New Version: {}</b>",
        "update_dialog_notes": "<b>What's New & Improvements:</b>",
        "update_dialog_later": "Later",
        "update_dialog_dl_btn": "📥  Download New Version",
        "update_dialog_install_btn": "🔄  Update & Restart",
        "update_dialog_cancel": "Cancel",
        "update_downloading": "Downloading... {:.1f} / {:.1f} MB ({}%)",
        "update_downloading_unknown": "Downloading... {:.1f} MB",
        "update_applying": "Applying update, restarting application...",
        "update_download_failed": "Download failed: {}",
        "update_open_browser": "🌐  Download in Browser",
        "update_dialog_no_notes": "<i>No detailed release notes provided for this version.</i>",
        "mode_btn_simple": "👁️ Simple",
        "mode_btn_edit": "🛠️ Advanced",
        "mode_tip": "Toggle Display Mode (Simple Viewer / Advanced Editor)",
        "toast_mode_simple": "Simple Viewing Mode active (Editing tools hidden)",
        "toast_mode_advanced": "Advanced Editing Mode active (All tools visible)",
        "filter_all_media": "All Media Files",
        "filter_images": "Images",
        "filter_videos": "Videos",
        "filter_audio": "Audio Files",
        "filter_playlists": "Playlists",
        "filter_all_files": "All Files",
        "unsupported_format_title": "Unsupported Format",
        "unsupported_format_msg": "This file format is not supported:\n{}",
        "anim_play_tip": "Play (Space)",
        "anim_pause_tip": "Pause (Space)",
        "anim_prev_frame_tip": "Previous Frame (,)",
        "anim_next_frame_tip": "Next Frame (.)",
        "anim_speed_tip": "Animation Speed (click to cycle)",
        "page_label": "Page {} / {}",
        "audio_format_label": "Audio File",
        "audio_unknown_artist": "Unknown Artist",
        "converting_fallback": "⏳ Converting to compatible format (FFmpeg)...",
        "fallback_failed": "Could not convert to compatible format:\n{}",
        "video_error_title": "Media Playback Error",
        "video_error_msg": "Could not play media:\n{}",
        "update_banner_dismiss_tip": "Dismiss Notification",
        "update_err_create": "Downloaded file could not be created.",
        "update_err_too_small": "Downloaded file is smaller than expected.",
        "update_err_incomplete": "Download was incomplete.",
        "update_err_invalid_exe": "Invalid Windows executable file.",
        "warning_title": "Warning",
        "info_title": "Information",
        "saved_title": "Saved",
        "playlist_title": "📋  Playlist",
        "playlist_default_name": "New Playlist",
        "playlist_new_btn": "📄 New",
        "playlist_new_tip": "New playlist",
        "playlist_open_btn": "📂 Open",
        "playlist_open_tip": "Open playlist",
        "playlist_save_btn": "💾 Save",
        "playlist_save_tip": "Save playlist",
        "playlist_add_current_btn": "+ Current",
        "playlist_add_current_tip": "Add current file or stream",
        "playlist_add_files_btn": "+ Files",
        "playlist_add_files_tip": "Select and add files",
        "playlist_remove_tip": "Remove selected item",
        "playlist_move_up_tip": "Move up",
        "playlist_move_down_tip": "Move down",
        "playlist_clear_btn": "🗑 Clear",
        "playlist_clear_tip": "Clear playlist",
        "playlist_count": "{} items",
        "playlist_count_one": "1 item",
        "playlist_open_dialog": "Open Playlist",
        "playlist_save_dialog": "Save Playlist",
        "playlist_add_files_dialog": "Add Files",
        "playlist_filter": "M3U Playlist (*.m3u8 *.m3u);;MediaViewer Playlist (*.mvpl);;All Files (*)",
        "playlist_load_failed": "Could not load playlist:\n{}",
        "playlist_save_failed": "Could not save playlist:\n{}",
        "stream_dialog_title": "Open Network Stream (RTSP / HLS / M3U)",
        "stream_tab_new": "New Stream",
        "stream_tab_saved": "Saved Streams",
        "stream_tab_m3u": "📂 M3U Lists",
        "stream_save_only_btn": "💾 Save to List",
        "stream_save_only_tip": "Add or update this stream in the saved list without playing",
        "stream_cancel_btn": "Cancel",
        "stream_play_btn": "▶ Play",
        "stream_url_label": "Stream URL (RTSP, HLS .m3u8, HTTP, M3U):",
        "stream_url_placeholder": "rtsp://, https://.../stream.m3u8, or http://...",
        "stream_url_hint": "💡 <i>Tip: Double-click any sample RTSP or HLS stream in the 'Saved Streams' tab to test.</i>",
        "stream_name_label": "Stream / Channel Name (Optional):",
        "stream_name_placeholder": "e.g. Living Room Camera, Sports TV",
        "stream_buffer_label": "Network & Buffer Mode:",
        "stream_mode_low_latency": "⚡ Low Latency (IP Camera / RTSP)",
        "stream_mode_balanced": "⚖️ Balanced (IPTV / HLS / Live)",
        "stream_mode_low_badge": "⚡ Low Latency",
        "stream_mode_balanced_badge": "⚖️ Balanced",
        "stream_save_checkbox": "Save this stream to bookmarks",
        "stream_saved_label": "Saved & Sample Streams:",
        "stream_delete_btn": "🗑️ Delete Selected",
        "stream_edit_btn": "✏️ Edit",
        "stream_local_m3u_label": "Auto-Discovered M3U / M3U8 Files:",
        "stream_pick_m3u_btn": "📂 Browse M3U File...",
        "stream_local_m3u_hint": "💡 <i>Downloads, Desktop, Documents, and Videos folders are scanned automatically. Opened lists are remembered.</i>",
        "stream_local_m3u_empty": "No .m3u / .m3u8 files found automatically — use 'Browse M3U File...' above.",
        "stream_pick_m3u_title": "Select M3U / M3U8 Playlist",
        "stream_pick_m3u_filter": "M3U Playlists (*.m3u *.m3u8);;All Files (*)",
        "stream_default_name": "Live Network Stream",
        "stream_invalid_url": "Please enter a valid stream URL (rtsp://, http://, https://, rtmp://, udp://) or a local .m3u/.m3u8 file.",
        "stream_select_from_list": "Please select a stream from the list.",
        "stream_select_m3u": "Please select an M3U file from the list.",
        "stream_select_to_edit": "Please select a stream from the list to edit.",
        "stream_saved_msg": "'{}' has been added to saved streams.",
        "stream_no_active": "No live network stream is currently playing.",
        "stream_bookmark_title": "Add Stream to Bookmarks",
        "stream_bookmark_prompt": "Channel / Stream Name:",
        "m3u_read_failed": "Could not read M3U file:\n{}",
        "m3u_no_entries": "No valid streams or files were found in the M3U playlist.",
        "upscale_photo_only_title": "HD Upscale",
        "upscale_photo_only_msg": "Smart HD Upscale is only available for photos.\nPlease open a photo first.",
        "save_adjusted_title": "Save Adjusted Photo",
        "save_cropped_title": "Save Cropped Photo",
        "photo_saved_msg": "Photo saved successfully:\n{}",
        "crop_saved_msg": "Photo cropped and saved successfully:\n{}",
        "photo_save_failed": "Failed to save photo!",
        "ffmpeg_missing_title": "FFmpeg Not Found",
        "ffmpeg_missing_msg": "FFmpeg was not found for this video operation.\nPlease make sure FFmpeg is installed.",
        "invalid_filename_title": "Invalid File Name",
        "cannot_overwrite_source": "Cannot overwrite the original file directly.\nPlease choose a different file name.",
        "video_processing_title": "Processing Video",
        "video_crop_save_title": "Save Cropped Video",
        "video_trim_save_title": "Save Trimmed Video",
        "video_crop_progress": "Cropping and trimming video, please wait...",
        "video_trim_progress": "Trimming and saving video, please wait...",
        "video_done_title": "Operation Completed",
        "video_trim_done_msg": "Video saved successfully:\n{}\n\nWould you like to open the new video now?",
        "video_process_error_title": "Processing Error",
        "video_process_error_msg": "Could not process video:\n{}",
        "video_transcode_save_title": "Save as Compatible MP4",
        "video_transcode_progress": "Converting video to standard H.264 MP4...\nPlease wait.",
        "video_transcode_title": "Converting Video",
        "video_transcode_done_title": "Conversion Completed",
        "video_transcode_done_msg": "Video converted to standard MP4 successfully:\n{}\n\nWould you like to open the converted video now?",
        "video_transcode_error_title": "Conversion Error",
        "video_transcode_error_msg": "Could not convert video:\n{}",
        "video_enhance_save_title": "Save Enhanced Video",
        "video_enhance_progress": "Denoising, sharpening, and enhancing video colors...\nPlease wait.",
        "video_enhance_title": "Enhancing Video",
        "video_enhance_done_msg": "Video enhanced and saved successfully:\n{}\n\nWould you like to open the enhanced video now?",
        "video_enhance_error_msg": "Could not enhance video:\n{}",
        "video_busy_msg": "Another video operation is already in progress.",
    }
}


class LocalizationManager:
    _instance: Optional["LocalizationManager"] = None

    def __new__(cls) -> "LocalizationManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._mode = "auto"  # "auto", "tr", "en"
            cls._instance._listeners: list[Callable[[str], None]] = []
            cls._instance._load_config()
        return cls._instance

    @property
    def mode(self) -> str:
        """Configured mode: 'auto', 'tr', or 'en'."""
        return self._mode

    @property
    def current_language(self) -> str:
        """Active language code: 'tr' or 'en'."""
        if self._mode == "auto":
            return detect_system_language()
        return self._mode

    def _load_config(self) -> None:
        try:
            if CONFIG_FILE.exists():
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._mode = data.get("language", "auto")
                    if self._mode not in ("auto", "tr", "en"):
                        self._mode = "auto"
        except Exception:
            self._mode = "auto"

    def _save_config(self) -> None:
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump({"language": self._mode}, f, indent=2)
        except Exception:
            pass

    def set_mode(self, mode: str) -> None:
        if mode not in ("auto", "tr", "en"):
            mode = "auto"
        if self._mode != mode:
            self._mode = mode
            self._save_config()
            for listener in list(self._listeners):
                try:
                    listener(self.current_language)
                except Exception:
                    pass

    def toggle_language(self) -> str:
        """Cycle between Auto -> EN -> TR -> Auto."""
        cur_lang = self.current_language
        if self._mode == "auto":
            # If auto currently picked tr, switch to explicit en; if en, switch to explicit tr
            new_mode = "en" if cur_lang == "tr" else "tr"
        elif self._mode == "en":
            new_mode = "tr"
        elif self._mode == "tr":
            new_mode = "auto"
        else:
            new_mode = "auto"

        self.set_mode(new_mode)
        return self.current_language

    def get_toast_message(self) -> str:
        cur = self.current_language.upper()
        if self._mode == "auto":
            return self.get("toast_lang_auto").format(cur)
        elif self._mode == "tr":
            return self.get("toast_lang_tr")
        else:
            return self.get("toast_lang_en")

    def add_listener(self, callback: Callable[[str], None]) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[str], None]) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def get(self, key: str, default: str = "") -> str:
        lang = self.current_language
        return STRINGS.get(lang, {}).get(key, STRINGS["tr"].get(key, default or key))


_loc = LocalizationManager()


def loc(key: str, default: str = "") -> str:
    """Get localized text for the active language."""
    return _loc.get(key, default)


def get_localization() -> LocalizationManager:
    """Get the singleton localization manager."""
    return _loc
