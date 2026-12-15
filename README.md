<div align="center">
  <img src="assets/logo.png" width="84" alt="Sayfa Logo" />
  <h1>Sayfa</h1>
  <p><strong>Çevrimdışı Masaüstü PDF Düzenleyici &amp; Çoklu Dosya Dönüştürücü</strong><br />
  <em>Offline Desktop PDF Editor &amp; Multi-Format File Converter for Windows</em></p>
  <p>
    <a href="https://github.com/Emingunler/sayfa/releases/latest">
      <img src="https://img.shields.io/badge/S%C3%BCr%C3%BCm-v1.2.0-2563EB?style=for-the-badge" alt="Sayfa v1.2.0" />
    </a>
    <a href="https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe">
      <img src="https://img.shields.io/badge/%C4%B0ndir-Sayfa.exe-06B6D4?style=for-the-badge" alt="Sayfa.exe İndir" />
    </a>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-1E293B?style=for-the-badge" alt="Windows" />
    <img src="https://img.shields.io/badge/%C3%87evrimd%C4%B1%C5%9F%C4%B1-Tam%20Yerel-10B981?style=for-the-badge" alt="Offline" />
  </p>
</div>

---

## İndir ve Güncelle (Download & Update)

### Tek Tıkla İndir (Kurulumsuz Windows `.exe`)

Doğrudan indirip kurulum yapmadan çalıştırın:

- **[Sayfa.exe İndir (Son Sürüm v1.2.0)](https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe)**
- Doğrudan bağlantı: `https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe`

### Uygulama İçi Tek Tıkla Güncelleme

Mevcut `Sayfa` sürümünüzü yeniden dosya aramadan uygulama içinden güncelleyebilirsiniz:
- Sol menüden **Ayarlar > Güncellemeler > Güncellemeleri Denetle** (*Settings > Updates > Check for Updates*) yolunu izleyin.
- Yeni sürüm bulunduğunda **Şimdi Güncelle** (*Update Now*) butonuna tıklayarak `.exe` sürümünü tek tıkla yenileyin.

### Tek Komutla Otomatik Kurulum ve Güncelleme (PowerShell)

Kaynak koddan sanal ortam (`.venv`) ile kurmak, mevcut kurulumu güncellemek ve Masaüstüne **Sayfa** kısayolu eklemek için PowerShell'de çalıştırın:

```powershell
irm https://raw.githubusercontent.com/Emingunler/sayfa/main/kur.ps1 | iex
```

---

## Öne Çıkan Özellikler

- **PDF Stüdyosu**
  - **Biçimi koruyan metin düzenleme** — Metni sayfa üzerinde veya sağ panelde düzenleyin. Sayfa, farklı yazı tiplerini, puntoları, renkleri ve kalın ya da italik vurguları ayrı ayrı korur.
  - **Yazı tipi eşleştirme** — Sayfa, Windows’ta yüklü yazı tiplerini ve PDF’de kullanılabilir durumda olan gömülü TrueType yazı tiplerini arar. Gerekirse Türkçe karakterleri destekleyen bir yazı tipi seçer.
  - **Taranmış PDF’lerde paragraf düzenleme** — Metin katmanı (OCR) bulunan taramalarda bir paragrafa tıklayıp yazın. Metin sütun genişliğine göre alt satıra geçer. Otomatik Sığdırma, alan daraldığında önce satır aralığını, gerekirse yazı boyutunu azaltır.
  - **Görsel ve Çizim Kaldırma:** Gömülü fotoğrafları ve vektör çizimleri üzerine gelindiğinde kesikli seçim çerçevesiyle vurgulama; metne zarar vermeden `Delete` ile kaldırma.
  - **Bölge Temizle:** Taranmış veya düzleştirilmiş PDF'lerdeki leke, çizgi ve izleri çevresindeki baskın arka plan rengiyle kapatarak temizleme.
  - **Görsel ve Şekil Ekleme:** `.png`, `.jpg`, `.jpeg`, `.webp` görsellerini sürüklenip orantılı boyutlandırılabilen canlı çerçeveyle yerleştirme; çizgi, dikdörtgen/çerçeve ve ok çizme (`Shift` kilitleme, renk, `1–10 pt` kalınlık, düz/kesikli ve dolgu seçenekleri).
  - **Hızlı İndirme, Farklı Kaydet ve Sayfa Yönetimi:** İşlem sonrası tek tıkla `İndirilenler` klasörüne **İndir** veya **Farklı Kaydet**, sayfa döndürme/sıralama/silme ve `Ctrl+Z` / `Ctrl+Y` geçmişi.
- **Karanlık/Aydınlık Tema, TR/EN Dil ve Tek Tıkla Güncelleme**
  - **Ayarlar** sekmesinden anlık Karanlık/Aydınlık mod, Türkçe/English dil geçişi ve GitHub Releases üzerinden tek tıkla güncelleme denetimi.
- **PDF Birleştir & Sırala**
  - Çoklu PDF ve görselleri sürükle-bırak ile sıralayarak tek PDF dosyasında birleştirme.
- **Evrensel Dosya Dönüştürücü**
  - Belgeler (`PDF`, `DOC`, `DOCX`, `TXT`, `MD`, `HTML`), görseller (`PNG`, `JPG`, `WEBP`, `AVIF`, `HEIC`, `SVG`), tablolar (`XLSX`, `XLS`, `CSV`, `TSV`, `JSON`, `YAML`, `TOML`, `Parquet`), arşivler (`ZIP`, `7Z`, `TAR`) ve medya (`MP3`, `WAV`, `MP4` vb.) biçimleri arasında yerel dönüştürme.
- **Tamamen Çevrimdışı ve Reklamsız**
  - Tüm işlemler cihazınızda yerel olarak çalışır; dosyalarınız dış sunuculara gönderilmez.

---

## Ekran Görüntüleri

### PDF Stüdyosu
![Sayfa PDF Stüdyosu](docs/screenshots/sayfa-studyo.png)

### Evrensel Dosya Dönüştürücü
![Sayfa Evrensel Dönüştürücü](docs/screenshots/sayfa-donusturucu.png)

---

## Geliştirme ve Paketleme

### Kaynak Koddan Çalıştırma (Windows / Python 3.12)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

### Headless Testleri Çalıştırma

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m unittest tests.test_desktop -v
```

### Tek Dosyalık `.exe` Derleme

Temiz `.venv` ortamından `dist/Sayfa.exe` paketini oluşturmak için (isteğe bağlı `-WriterRoot <LibreOffice klasörü>` parametresiyle):

```powershell
./paketle.ps1
```

---

## English Overview

**Sayfa** is an offline, ad-free Windows desktop PDF editor and multi-format file converter built with **PySide6** and **PyMuPDF**.

- **PDF Studio:** Span-level PDF text editing and multi-style rich-text block editing preserving individual colors/fonts/sizes, exact Windows font matching & Auto-Fit, embedded image/drawing removal without affecting text, background-matched region cleaning, draggable/resizable image insertion, shapes/arrows, Download & Save As, and full `Ctrl+Z` / `Ctrl+Y` undo history.
- **Scanned PDFs** — Edit paragraphs in scans that already have an OCR text layer. Text wraps to the column width. Auto-Fit adjusts line spacing and, if needed, font size to keep text clear of the next paragraph.
- **Settings & One-Click Updates:** Instant Dark/Light theme switching, Turkish/English localization, and built-in GitHub Releases updater under **Settings > Check for Updates**.
- **PDF Merge & Reorder:** Combine multiple PDFs and images into a single document via drag-and-drop ordering.
- **Universal File Converter:** Local offline conversion across documents, images (including HEIC/AVIF/SVG), spreadsheets/tabular data (Excel, CSV, Parquet, JSON, YAML, TOML), archives, and audio/video formats.
- **Download & Update:** [Latest Windows Release (`Sayfa.exe` v1.2.0)](https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe)
