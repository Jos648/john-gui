# John the Ripper — Local Web GUI

## Qurulum
1. Bu qovluğu (`john-gui`) açıb içinə `john-1.9.0-jumbo-1-win64` qovluğunu da **eyni səviyyədə** qoy. Struktur belə olmalıdır:

```
john-gui/
  app.py
  start.bat
  start.sh
  requirements.txt
  templates/
  static/
  john-1.9.0-jumbo-1-win64/
    run/
      john.exe
      ...
```

(Yəni yüklədiyin zip-i həmin yerə extract et ki, `john-1.9.0-jumbo-1-win64` qovluğu `john-gui`-nin içində olsun.)

## İşə salmaq

**Windows:** `start.bat` üzərinə iki dəfə klik et.

**Linux/macOS/WSL:** terminalda:
```
./start.sh
```

Hər iki skript avtomatik:
- Python virtual environment yaradır
- Flask-ı quraşdırır
- Serveri `http://127.0.0.1:5000` ünvanında başladır
- Brauzeri avtomatik açır

## İstifadə
1. Hash faylını və ya hədəf faylı (zip/rar/pdf/docx/kdbx və s.) yüklə.
2. Lazımdırsa "Hash-a çevir" düyməsi ilə avtomatik hash çıxar.
3. Hücum rejimini seç (Wordlist+Rules / Incremental / Mask / Single).
4. "Başlat" bas, canlı logu izlə.
5. "Nəticələri göstər" ilə tapılan parolları gör (`john --show`).

## Qeyd
Yalnız öz sahib olduğun fayllar/hesablar və ya açıq icazən olan sistemlər üçün istifadə et.
