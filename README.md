# J.A.R.V.I.S — Personal AI Desktop Assistant

**JARVIS**, Windows bilgisayarlar için Python ile geliştirilen kişisel yapay zekâ ve masaüstü asistanı projesidir.

Modern bir masaüstü arayüzü üzerinden yapay zekâ ile sohbet etmeyi, sesli komutlar kullanmayı ve bilgisayarın çeşitli işlevlerini yönetmeyi amaçlar.

> Project status: Active Development


<p align="center">
  <a href="https://github.com/sponsors/selimstone">
    <img src="https://img.shields.io/badge/Sponsor-Selim%20on%20GitHub-ea4aaa?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor on GitHub" />
  </a>
</p>

## ✨ Özellikler

- **Yapay Zekâ:** OpenRouter üzerinden yapay zekâ destekli sohbet.
- **Sesli Asistan:** Sesli komutları algılama ve sesli yanıt verme.
- **Bilgisayar Kontrolü:** Desteklenen sistem işlemlerini komutlarla gerçekleştirme.
- **Uygulama Yönetimi:** Desteklenen uygulamaları açma ve kapatma.
- **Sistem Takibi:** CPU, RAM, disk ve batarya bilgilerini görüntüleme.
- **Ekran Görüntüsü:** Bilgisayar ekranının görüntüsünü alma.
- **İnternet ve Wi-Fi:** Ağ bağlantısı bilgilerini kontrol etme.
- **Otomatik Güncelleme:** Güncelleme altyapısı üzerinden yeni sürümlere geçiş.
- **Modern Arayüz:** CustomTkinter ile hazırlanmış koyu temalı masaüstü paneli.

## 🖥️ Kullanılan Teknolojiler

- Python
- CustomTkinter
- OpenRouter API
- Vosk
- SoundDevice
- PyAutoGUI
- Pyttsx3
- Requests
- Windows sistem araçları

## 📋 Gereksinimler

- Windows 10 veya Windows 11
- Python 3.11 veya uyumlu sürüm
- İnternet bağlantısı
- OpenRouter API anahtarı
- Proje için gerekli Vosk ses modeli

## ⚙️ Kurulum

Projeyi bilgisayarına klonla:

```bash
git clone https://github.com/KULLANICI_ADIN/JARVIS.git
cd JARVIS
```

Sanal ortam oluştur:

```bash
python -m venv venv
```

Sanal ortamı etkinleştir:

```powershell
.\venv\Scripts\Activate.ps1
```

Gerekli Python paketlerini kur:

```bash
pip install -r requirements.txt
```

Proje kök dizininde `.env` dosyası oluştur ve API anahtarını ekle:

```env
OPENROUTER_API_KEY=API_ANAHTARIN
```

Vosk modelini proje içerisindeki `model` klasörüne yerleştir.

Uygulamayı başlat:

```bash
py app.py
```

## 📁 Proje Yapısı

```text
JARVIS/
│
├── app.py
├── updater.py
├── create_release_zip.py
├── build_jarvis.bat
├── jarvis.ico
├── requirements.txt
├── .env
├── model/
│
└── README.md
```

## 🔐 Güvenlik

- API anahtarlarını herkese açık depolarda paylaşma.
- `.env` dosyasını GitHub'a yükleme.
- Kişisel erişim bilgilerini ve gizli yapılandırmaları paylaşma.
- `.gitignore` dosyasında gizli dosyaların hariç tutulduğundan emin ol.

## 🚀 Geliştirme

JARVIS sürekli geliştirilen bir kişisel asistan projesidir. Yeni özellikler, performans iyileştirmeleri ve hata düzeltmeleri geliştirme sürecinde eklenmektedir.

## 👨‍💻 Geliştirici

**JARVIS Desktop — Personal AI Assistant**

Python ile geliştirilen bağımsız bir masaüstü asistanı projesi.

---

*J.A.R.V.I.S — Your Personal AI Assistant.*