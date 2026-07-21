# SYLA ⭐

![Python](https://img.shields.io/badge/python-3.7+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

Hızlı, çok iş parçacıklı (multithreaded), sıfır harici bağımlılığa sahip TCP port tarayıcı. Python standart kütüphanesi dışında hiçbir şey kurmanıza gerek yok.

```text
  ███████╗██╗   ██╗██╗      █████╗
  ██╔════╝╚██╗ ██╔╝██║     ██╔══██╗
  ███████╗ ╚████╔╝ ██║     ███████║
  ╚════██║  ╚██╔╝  ██║     ██╔══██║
  ███████║   ██║   ███████╗██║  ██║
  ╚══════╝   ╚═╝   ╚══════╝╚═╝  ╚═╝
 SYLA v1.0.0
```

> **"SYLA ne demek?"**
> Synchronized Yield and Link Analyser (SYLA) — hedefe TCP bağlantıları kurarak (Synchronized handshake) ağ yollarından (Link) dönen tepkileri toplayan (Yield) ve bunları analiz eden (Analyser) bir araç.

## Neden bu araç?

Nmap harika bir araç, ama adeta bir "kara kutu". Bu projeyi, port taramanın nasıl çalıştığını göstermek için sıfırdan yazdım: TCP 3-way handshake, threading ile paralel tarama, banner grabbing ile servis tespiti — hepsi tek dosyada, açıklamalı ve okunabilir.

## Özellikler

- ⚡ Çok iş parçacıklı tarama — yüzlerce portu saniyeler içinde tarar
- 🔍 Banner grabbing — açık portlardaki servisi tanımaya çalışır (SSH, HTTP, FTP, MySQL...)
- 🎯 Esnek port seçimi — tekil, aralık, liste veya `--top-ports` ile en sık kullanılan portlar
- 🎨 Renkli, okunaklı terminal çıktısı
- 📦 Sıfır bağımlılık — sadece Python 3 standart kütüphanesi (3.7 veya üstü)

## Kurulum

```bash
git clone [https://github.com/sila-24/syla_scanner.git](https://github.com/sila-24/syla_scanner.git)
cd syla_scanner
python3 syla_scanner.py --help
```

## Kullanım

```bash
# 1-1024 arası portları tara (varsayılan)
python3 syla_scanner.py -t 192.168.1.1

# Belirli portları tara
python3 syla_scanner.py -t 192.168.1.1 -p 22,80,443,8080

# Port aralığı
python3 syla_scanner.py -t 192.168.1.1 -p 1-65535 --threads 300

# En sık kullanılan ~20 portu hızlıca tara
python3 syla_scanner.py -t scanme.nmap.org --top-ports
```

## ⚠️ Yasal Uyarı

Bu aracı sadece kendi sahip olduğun sistemlerde, izinli pentest ortamlarında veya açıkça izin verilmiş hedeflerde kullan. İzinsiz port taraması birçok ülkede suç teşkil eder.

## Nasıl çalışır?

1. Hedef hostname ise DNS ile IP'ye çözülür.
2. Taranacak portlar bir `queue.Queue`'ya yüklenir.
3. N adet thread aynı kuyruktan port çekip `connect_ex()` ile TCP bağlantısı dener (klasik "connect scan").
4. Bağlantı başarılıysa, servis kendini tanıtıyorsa (banner) okunur, tanıtmıyorsa (örn. HTTP) minimal bir istek gönderilip cevap beklenir.
5. Sonuçlar thread-safe bir liste üzerinde toplanıp ekrana yazılır.

## Örnek

![SYLA tarama çıktısı 1](assets/help_menu.png)
![SYLA tarama çıktısı 2](assets/example_usage.png)

## Lisans

[MIT](LICENSE) © 2026 sila-24