# Sayfa

Windows masaüstü arayüzü PySide6 Qt Widgets kullanır. Giriş noktası `main.py`, ekranlar `studio/`, disk dönüştürücüleri `converters/`, logo ve ikon dosyaları `assets/` altındadır. Qt sahne koordinatları PDF'in döndürülmüş sayfa koordinatlarını izler. Metin, görsel ve çizim düzenlemelerinde PyMuPDF'in döndürülmemiş koordinatları kullanılır.

Windows üzerinde Python 3.12 ortamına `requirements.txt` paketlerini kurun. Kaynaktan belge dönüşümleri için LibreOffice klasörünü `SAYFA_WRITER` veya `STUDIOPDF_WRITER` ile belirtebilirsiniz. `baslat.bat` paketli uygulamayı veya kaynak giriş noktasını çalıştırır. `paketle.ps1 -WriterRoot <LibreOffice klasörü>` simgeyi (`assets/app.ico`), logoyu (`assets/logo.png`), Qt eklentilerini, FFmpeg, Pandoc ve Writer araçlarını içeren tek dosyalık `dist/Sayfa.exe` üretir.
