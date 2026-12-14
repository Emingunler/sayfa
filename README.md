<div align="center">
  <img src="assets/logo.png" width="84" alt="Sayfa Logo" />
  <h1>Sayfa</h1>
  <p><strong>Çevrimdışı Masaüstü PDF Düzenleyici &amp; Çoklu Dosya Dönüştürücü</strong><br />
  <em>Offline Desktop PDF Editor &amp; Multi-Format File Converter for Windows</em></p>
</div>

---

## İndirme ve Kurulum

### Tek Tıkla İndir (Kurulumsuz Windows `.exe`)

Doğrudan indirip kurulum yapmadan çalıştırın:

- **[Sayfa.exe İndir (Son Sürüm)](https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe)**
- Doğrudan bağlantı: `https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe`

### Tek Komutla Otomatik Kurulum (PowerShell)

Kaynak koddan sanal ortam (`.venv`) ile kurmak ve Masaüstüne **Sayfa** kısayolu eklemek için PowerShell'de çalıştırın:

```powershell
irm https://raw.githubusercontent.com/Emingunler/sayfa/main/kur.ps1 | iex
```

---

## Öne Çıkan Özellikler

- **PDF Stüdyosu**
  - **Gerçek Metin Düzenleme ve Silme:** Vektör ve taranmış (OCR) PDF belgelerinde metin satırlarını doğrudan seçip düzenleme veya kaldırma.
  - **Görsel ve Çizim Kaldırma:** Gömülü fotoğrafları ve vektör çizimleri üzerine gelindiğinde kesikli seçim çerçevesiyle vurgulama; metne zarar vermeden `Delete` ile kaldırma.
  - **Bölge Temizle:** Taranmış veya düzleştirilmiş PDF'lerdeki leke, çizgi ve izleri çevresindeki baskın arka plan rengiyle kapatarak temizleme.
  - **Görsel ve Şekil Ekleme:** `.png`, `.jpg`, `.jpeg`, `.webp` görsellerini sürüklenip orantılı boyutlandırılabilen canlı çerçeveyle yerleştirme; çizgi, dikdörtgen/çerçeve ve ok çizme (`Shift` kilitleme, renk, `1–10 pt` kalınlık, düz/kesikli ve dolgu seçenekleri).
  - **Sayfa Yönetimi ve Geçmiş:** Sayfa döndürme, sıralama, silme, beyaz kapatıcı, vurgulama, filigran ve tüm adımlar için `Ctrl+Z` / `Ctrl+Y` geçmişi.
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

- **PDF Studio:** Edit or delete real PDF text (including scanned OCR PDFs), detect and remove embedded images and vector drawings without affecting text, clean scanned regions with background-matched patching, insert draggable/resizable images (`.png`, `.jpg`, `.jpeg`, `.webp`), and draw lines, rectangles, and arrows with full `Ctrl+Z` / `Ctrl+Y` undo history.
- **PDF Merge & Reorder:** Combine multiple PDFs and images into a single document via drag-and-drop ordering.
- **Universal File Converter:** Local offline conversion across documents, images (including HEIC/AVIF/SVG), spreadsheets/tabular data (Excel, CSV, Parquet, JSON, YAML, TOML), archives, and audio/video formats.
- **Download:** [Latest Windows Release (`Sayfa.exe`)](https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe)
