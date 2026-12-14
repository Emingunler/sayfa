# Sayfa

Windows için PySide6 tabanlı PDF düzenleme, birleştirme ve evrensel dosya dönüştürme masaüstü uygulaması.

## Tek Tıkla İndir (Kurulumsuz .exe)

[Sayfa.exe İndir (Son Sürüm)](https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe)

Doğrudan indirme bağlantısı: `https://github.com/Emingunler/sayfa/releases/latest/download/Sayfa.exe`

## Tek Komutla Otomatik Kurulum (PowerShell)

```powershell
irm https://raw.githubusercontent.com/Emingunler/sayfa/main/kur.ps1 | iex
```

Bu komut uygulamayı `%LOCALAPPDATA%\Sayfa` klasörüne indirir, `.venv` sanal ortamını kurar, Masaüstüne **Sayfa** kısayolu ekler ve uygulamayı başlatır.

## Özellikler

- **PDF Stüdyosu**
  - Gerçek metin seçme, düzenleme ve silme (vektör ve taranmış OCR PDF desteği).
  - Gömülü fotoğrafları ve vektör çizimleri üzerine gelindiğinde kesikli çerçeveyle vurgulama ve metne dokunmadan kaldırma (`Delete`).
  - Canlı sürüklenebilir ve köşelerinden orantılı boyutlandırılabilir çerçeveyle görsel ekleme (`.png`, `.jpg`, `.jpeg`, `.webp`).
  - Çizgi, dikdörtgen/çerçeve ve ok araçları (`Shift` ile yatay/dikey veya kare kilitleme, renk seçimi, `1–10 pt` kalınlık, düz/kesikli çizgi, şeffaf veya dolgulu dikdörtgen).
  - Taranmış ve düzleştirilmiş PDF'lerde leke/çizgi alanlarını arka plan rengiyle temizleyen **Bölge Temizle**, beyaz kapatıcı, vurgulama ve filigran araçları.
  - Sayfa döndürme, sıralama, silme ve tüm işlemler için `Ctrl+Z` / `Ctrl+Y` geçmişi.
- **PDF Birleştir & Sırala**
  - Birden fazla PDF ve görseli sürükle-bırak ile sıralayarak tek PDF belgesinde birleştirme.
- **Evrensel Dönüştürücü**
  - Belgeler, görseller, tablolar, arşivler ve medya dosyaları arasında yerel dönüştürme.

## Proje Yapısı

- `main.py` — Uygulama ve dönüştürücü alt süreç giriş noktası
- `studio/` — PySide6 masaüstü arayüzü ve `PyMuPDF` belge modeli (`PdfModel`, `Editor`, `Window`)
- `converters/` — Belge, görsel, tablo, arşiv, PDF ve medya dönüştürücüleri
- `assets/` — Uygulama logosu ve çok katmanlı ikon üreticileri (`logo.png`, `app.ico`)
- `tests/` — Headless masaüstü, biçim ve paket doğrulama testleri
- `requirements.txt` — Python bağımlılıkları
- `paketle.ps1` — Tek dosyalık `dist/Sayfa.exe` derleme betiği

## Kurulum (Windows / Python 3.12)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Çalıştırma ve Test

Uygulamayı kaynaktan başlatmak için:

```powershell
.\.venv\Scripts\python.exe main.py
```

Headless arayüz testlerini pencere açmadan çalıştırmak için:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m unittest tests.test_desktop -v
```

## Paketleme (`.exe` Derleme)

Tek dosyalık `dist/Sayfa.exe` üretmek için (isteğe bağlı olarak `-WriterRoot <LibreOffice klasörü>` ile):

```powershell
./paketle.ps1
```
