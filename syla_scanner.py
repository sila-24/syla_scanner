"""SYLA - TCP port tarayıcı,
 detaylar için README.md'ye bakınız.
 Sadece izinli sistemlerde kullanınız."""


import argparse       # Komut satırından gelen seçenekleri okumak için
import socket          # Portlara bağlanırken kullandığımız temel araç (ağ bağlantısı kurmak için şarttır)
import threading       # Aynı anda birden fazla portu tarayarak işi hızlandırmak için
import queue           # Thread'ler arasında portları düzenli paylaştırmak için kuyruk veri yapısı
import sys             # Programdan düzgünce çıkmak veya hata mesajı vermek için


BANNER = """
  ███████╗██╗   ██╗██╗      █████╗
  ██╔════╝╚██╗ ██╔╝██║     ██╔══██╗
  ███████╗ ╚████╔╝ ██║     ███████║
  ╚════██║  ╚██╔╝  ██║     ██╔══██║
  ███████║   ██║   ███████╗██║  ██║
  ╚══════╝   ╚═╝   ╚══════╝╚═╝  ╚═╝

 SYLA v1.0.0  —  by sila-24
 Synchronized Yield and Link Analyzer
"""


class Renk:
    """Terminal çıktılarını renklendirmek için tanımladım.
    Dışarıdan colorama gibi bir kütüphane kurmak istemedim, bu script
    tek başına çalışarak bağımlılığı azaltmamı sağladı."""
    YESIL   = "\033[92m"    # Açık portlar yeşil, göze hitap etsin diye
    KIRMIZI = "\033[91m"    # Kapalı portlar kırmızı, direkt dikkat çeksin
    SARI    = "\033[93m"    # Filtrelenmiş portlar (güvenlik duvarı varsa) sarı
    MAVI    = "\033[94m"    # Bilgilendirme mesajlarını maviyle yazıyorum
    GRI     = "\033[90m"    # Önemsiz detaylar gri, göz yormasın
    KALIN   = "\033[1m"
    RESET   = "\033[0m"     # Bunu yapmazsam tüm terminal aynı renge boyanır


# Port numarasına bakarak "bu portta genelde şu servis çalışır" diye tahmin
# yürütmek için bir dictionary tanımladım. Asıl tespiti porttan gelen yanıta göre yapıyorum,
# burası sadece yanıt gelmezse devreye giren yedek planım.
BILINEN_PORTLAR = {
    21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS",
    80: "HTTP", 110: "POP3", 111: "RPCbind", 135: "MSRPC",
    139: "NetBIOS", 143: "IMAP", 443: "HTTPS", 445: "SMB",
    993: "IMAPS", 995: "POP3S", 1723: "PPTP", 3306: "MySQL",
    3389: "RDP", 5432: "PostgreSQL", 5900: "VNC", 6379: "Redis",
    8080: "HTTP-Proxy", 8443: "HTTPS-Alt", 27017: "MongoDB",
}

# --top-ports ile çağrılan en popüler 20 port. Hızlı bir ön tarama için ideal oluyor.
TOP_PORTLAR = [21, 22, 23, 25, 53, 80, 110, 111, 135, 139,
               143, 443, 445, 993, 995, 3306, 3389, 5900, 8080, 8443]


def port_sirasina_gore(sonuc):
    """Sonuçları ekrana basarken port numarasına göre küçükten
    büyüğe sıralı yazdırmak için oluşturdum."""
    return sonuc["port"]


def port_araligini_coz(port_str):
    """Kullanıcıdan gelen port bilgisi her türlü formatta olabilir.
    "22,80,443" mü yazdı? "1-1024" mü yazdı? Yoksa "22,80,1000-2000"
    gibi karışık bir şey mi yazdı? Hepsini anlayıp sade bir
    listeye çeviriyorum. Aynı port iki kere eklenmesin diye set kullandım."""
    portlar = set()
    for parca in port_str.split(","):
        parca = parca.strip()
        if "-" in parca:
            baslangic, bitis = parca.split("-")
            portlar.update(range(int(baslangic), int(bitis) + 1))
        else:
            portlar.add(int(parca))

    for port in portlar:
        if port < 1 or port > 65535: #Tüm portların aralığını kontrol ettim çünkü eğer beklenmeyen bir sayı gelirse program çökmesin.
            print(f"{Renk.KIRMIZI}[!] Hata: Gecersiz bir port veya port araligi belirttiniz. "
                  f"Portlar 1 ile 65535 arasinda olmali.{Renk.RESET}")  #Kullanıcıya haber verdim
            sys.exit(1) #Programımın güvenli bir şekilde 1 hata koduyla çıkış yapmasını sağlar.

    return sorted(portlar)


def yanit_al(sock, port):
    """Bir porta bağlandıktan sonra karşı tarafın bize bir şey söyleyip
    söylemediğini kontrol ediyorum. Mesela SSH bağlanır bağlanmaz
    "OpenSSH" diye verdiği yanıtla kendini belli eder. HTTP gibi suskun servisler içinse
    ufak bir istek gönderip onları konuşturmaya çalışıyorum."""
    try:
        sock.settimeout(1.0)
        veri = sock.recv(256)  # Önce sessizce dinleyelim
        if veri:
            return veri.decode(errors="ignore").strip()  #gelen cevabı decode edip anlamlandırdım
    except socket.timeout:
        pass  # Cevap gelmezse o portu pas geçmesini sağladım
    except OSError:
        return ""

    # HTTP ve türevleri genelde ilk adımı atmaz, ben attım
    if port in (80, 8080, 8000, 8443, 443):
        try:
            sock.sendall(b"HEAD / HTTP/1.0\r\n\r\n") #küçük bir istekte bulundum
            veri = sock.recv(256)
            return veri.decode(errors="ignore").strip()
        except OSError:
            return ""
    return ""


def servis_tahmin_et(port, yanit):
    """Porttan gelen yanıt metnine bakıp hangi servisin çalıştığını
    anlamaya çalışıyorum. Yanıtın içinde "nginx", "Apache" gibi tanıdık
    kelimeler var mı diye kontrol ediyorum. Eğer yanıttan bir şey
    çıkaramazsam, o zaman en başta tanımladığım BILINEN_PORTLAR
    sözlüğüne bakıp port numarasından tahmin yürüttüm."""
    yanit_kucuk = yanit.lower()
    imzalar = {
        "ssh": "SSH", "ftp": "FTP", "smtp": "SMTP",
        "nginx": "Nginx", "apache": "Apache", "microsoft-iis": "IIS (Windows)",
        "http": "HTTP", "mysql": "MySQL", "postgres": "PostgreSQL", "redis": "Redis",
    }
    for anahtar, servis_adi in imzalar.items():
        if anahtar in yanit_kucuk:
            return servis_adi
    # Yanıttan bir şey çıkmazsa, yedek plana geçeriz: port numarasından tahmin ettirdim
    return BILINEN_PORTLAR.get(port, "bilinmiyor")


def portu_tara(hedef_ip, port, timeout):
    """İşin en önemli yeri burası. Tek bir porta bağlanmayı deniyorum.
    Neden SYN (yarı-açık) tarama değil de düz connect() yaptım? Çünkü SYN
    taraması root yetkisi ve özel soket işlemleri istiyor. Ama düz connect() haliyle
    script'i herkes, her işletim sisteminde çalıştırabilir.Bu yüzden daha kullanışlı. Hız olarak
    biraz kaybım var ama taşınabilirlik daha önemli."""

    sonuc = {"port": port, "durum": "closed", "servis": "", "yanit": ""} #başlangıçta port ve durum bilgisi veriyorum sadece
                                                                         #başlangıçta hedef portu default olarak closed başlattım
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        # connect_ex() i neden seçtim? Hata fırlatmaz, sadece bir kod döner.
        # 0 dönerse bağlantı başarılı, port açık demektir.

        sonuc_kodu = sock.connect_ex((hedef_ip, port))
        if sonuc_kodu == 0:
            sonuc["durum"] = "open"
            # Port açık, şimdi yukarıda yazdığım yanıt alma fonksiyonunu çağırıyorum
            yanit = yanit_al(sock, port)
            sonuc["yanit"] = yanit #porttan gelen yanıtı o port için sözlüğüne kaydettim
            # Yanıta bakıp servisi tahmin etmek için yine daha önce tanımlamış olduğum fonksiyonu çağırdım
            sonuc["servis"] = servis_tahmin_et(port, yanit)

        else:
            sonuc["durum"] = "closed"
    except (socket.timeout, OSError):
        # Zaman aşımı olduysa port büyük ihtimal güvenlik duvarına takılmıştır
        sonuc["durum"] = "filtered"

    finally:
        sock.close()  #en son işim bitince ağ bağlantısını kapattım
    return sonuc


def worker(port_kuyrugu, sonuclar, kilit, hedef_ip, timeout, ilerleme, toplam):
    """Her bir thread'in çalıştırdığı döngü. Kuyruktan bir port alır,
    onu tarar, sonucu ortak listeye ekler, sonraki portu kapar.
    Kuyruk tamamen boşalana kadar bu şekilde sırasıyla tüm portları ele alır.

    Neden kuyruk kullandım? Diyelim 100 thread var, 1000 port var.
    Her thread'e "sen şu 10 portu tara" diye önceden paylaştırmak yerine
    hepsinin ortak bir kuyruktan çekmesi çok daha pratik. Hem hiçbir port
    boşta kalmaz, hem de iki kere taranmaz."""

    while True:
        try:
            port = port_kuyrugu.get_nowait()  #kuyruktan bekleme yapmadan portu aldım

        except queue.Empty: #Eğer kuyruk boşsa
            return  # İş bitti,taranacak port kalmadı, bu thread kendini sonlandırsın

        # Az önce tanımladığım portu_tara() fonksiyonunu çağırdım
        sonuc = portu_tara(hedef_ip, port, timeout)

        # Birden fazla thread aynı anda listeye yazmaya kalkarsa veri
        # birbirine girer. O yüzden kilit (lock) kullandım. Aynı anda
        # sadece bir thread bu bloğa girebilir.Kilit kullanmam sayesinde 
        # Race condition durumunu önledim.
        with kilit:
            sonuclar.append(sonuc)
            ilerleme["tamamlanan"] += 1  #her port taraması sonucu ilerleme sayısını 1 arrtırıyorum
            yuzde = int((ilerleme["tamamlanan"] / toplam) * 100) #Genelde toollarda bu miktarı sayı olarak değil yüzdesel olarak verildiği için aynı şekilde yüzdesel orana çevirdim

            # Aynı satırı sürekli güncelleyerek ilerleme çubuğu yaptım
            sys.stdout.write(f"\r{Renk.GRI}[*] Taranıyor... %{yuzde} "
                             f"({ilerleme['tamamlanan']}/{toplam}){Renk.RESET}")
            sys.stdout.flush()

        port_kuyrugu.task_done()  # Bu port bitti, kuyruğa haber verdirdim

        #Bu şekilde sırayla bir kuyruktaki tüm portları işledim
        #Threadlerin alıp direkt kullanacakları worker fonksiyonum


def sonuclari_yazdir(hedef, hedef_ip, sonuclar):
    """Tarama tamamlandıktan sonra sonuçları düzgün bir tablo şeklinde
    ekrana bastırdım. Açık portları yeşil, kapalıları kırmızı,
    filtrelenmiş olanları sarı ile gösterdim ki tek bakışta
    neyin ne olduğu anlaşılsın."""
    # Önce sonuçları durumlarına göre ayırıyorum
    acik = [s for s in sonuclar if s["durum"] == "open"]
    kapali = [s for s in sonuclar if s["durum"] == "closed"]
    filtreli = [s for s in sonuclar if s["durum"] == "filtered"]

    print("\n")
    print(f"{Renk.KALIN}{Renk.MAVI}=== Tarama Sonuçları ==={Renk.RESET}")
    print(f"Hedef        : {hedef} ({hedef_ip})")
    print(f"Taranan port : {len(sonuclar)}")
    print(f"{Renk.YESIL}Açık: {len(acik)}{Renk.RESET}  "
          f"{Renk.KIRMIZI}Kapalı: {len(kapali)}{Renk.RESET}  "
          f"{Renk.SARI}Filtrelenmiş: {len(filtreli)}{Renk.RESET}\n")

    if not acik:
        print(f"{Renk.GRI}Açık port bulunamadı.{Renk.RESET}")
        return

    baslik = (Renk.KALIN + "PORT".ljust(8) + "DURUM".ljust(10) +
              "SERVİS".ljust(15) + "YANIT" + Renk.RESET)
    print(baslik)
    print("-" * 70)

    # Açık portları yazdırmadan önce, daha önce yazdığım port_sirasina_gore()
    # fonksiyonunu kullanarak port numarasına göre sıralıyorum
    for s in sorted(acik, key=port_sirasina_gore):
        yanit_kisa = (s["yanit"][:40] + "...") if len(s["yanit"]) > 40 else s["yanit"]
        satir = (Renk.YESIL + str(s["port"]).ljust(8) + "open".ljust(10) + Renk.RESET +
                 s["servis"].ljust(15) + Renk.GRI + yanit_kisa + Renk.RESET)
        print(satir)


def argumanlari_olustur():
    """Kullanıcının komut satırında yazabileceği tüm seçenekleri burada
    tanımlıyorum. argparse kütüphanesi sayesinde --help yazdığında
    otomatik olarak güzel bir yardım metni çıkmasını sağladım."""
    parser = argparse.ArgumentParser(
        prog="SYLA",
        description="SYLA — Aynı anda birden fazla portu tarayabilen hızlı TCP tarayıcı.",
        epilog="Örnek: python3 scanner.py -t 192.168.1.10 -p 1-1024 --threads 200",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-t", "--target", required=False, default=None,
                        help="Hedef IP adresi veya alan adı. --about kullanılmıyorsa zorunludur.")
    grup = parser.add_mutually_exclusive_group()
    grup.add_argument("-p", "--ports", default=None,
                      help="Taranacak port(lar). '22,80,443' veya '1-1024' gibi. Varsayılan: 1-1024")
    grup.add_argument("--top-ports", action="store_true",
                      help="En yaygın 20 portu tara, hızlı keşif için")
    parser.add_argument("--threads", type=int, default=100,
                        help="Aynı anda kaç iş parçacığı(thread) çalışsın (varsayılan: 100)")
    parser.add_argument("--timeout", type=float, default=1.0,
                        help="Her bağlantı için süre sınırı, saniye (varsayılan: 1.0)")
    parser.add_argument("--no-banner", action="store_true",
                        help="Açılış banner'ını gösterme")
    parser.add_argument("--about", action="store_true",
                        help="SYLA isminin ne anlama geldiğini göster")
    return parser


def about_goster():
    """Terminalden --about seçeneğiyle çağrılıyor. Aracımın isminin nereden geldiğini merak
    edenler için ufak bir açıklama yaptım."""
    print(f"{Renk.KALIN}{Renk.MAVI}SYLA{Renk.RESET} = "
          f"{Renk.KALIN}Synchronized Yield and Link Analyzer{Renk.RESET}")


def main():
    """Programın ana akışı. Adım adım:
    1. Kullanıcının ne istediğini anla
    2. Hedef IP'yi çözümle
    3. Port listesini hazırla
    4. Thread'leri başlatıp taramayı yap
    5. Sonuçları yazdır"""

    # Adım 1: Kullanıcının komut satırında yazdıklarını oku
    parser = argumanlari_olustur()
    args = parser.parse_args()

    # Eğer sadece isim merakı varsa, açıkla ve çık
    if args.about:
        about_goster()
        sys.exit(0)

    # Hedef verilmemişse kullanıcıyı uyar
    if not args.target:
        parser.error("-t/--target yazmayı unuttunuz")

    # Kullanıcıya açılış banner'ını göster
    if not args.no_banner:
        print(f"{Renk.MAVI}{BANNER}{Renk.RESET}")

    # Adım 2: Alan adı verilmiş olabilir, IP'ye çevirmem lazım
    try:
        hedef_ip = socket.gethostbyname(args.target)

    except socket.gaierror: #DNS çevirisi sırasında bir hata çıkarsa
        print(f"{Renk.KIRMIZI}[!] Hata: '{args.target}' diye bir adres bulamadım. "
              f"İnternet bağlantını kontrol et.{Renk.RESET}")
        sys.exit(1) #hata koduyla çıkış yaptırdım

    # Adım 3: Port listesini oluşturdum
    if args.top_ports: #Eğer kullanıcı daha önce tanımladığım top_portsları belirtmişse
        portlar = TOP_PORTLAR  # Taranacak portları daha önce tanımladığım TOP_PORTLAR olarak ayarladım hızlı tarama için

    elif args.ports:
        # Kullanıcı kendi port aralığını verdi, yukarıda yazdığım çeviriciyle listeye dönüştürmeyi sağladım
        portlar = port_araligini_coz(args.ports)

    else:
        portlar = list(range(1, 1025))  # Hiçbir şey yazmadıysa ilk 1024 portu tarasın

    print(f"{Renk.MAVI}[*] Hedef      : {args.target} ({hedef_ip}){Renk.RESET}")
    print(f"{Renk.MAVI}[*] Port sayısı: {len(portlar)}{Renk.RESET}")
    print(f"{Renk.MAVI}[*] Aynı anda  : {min(args.threads, len(portlar))} iş parçacığı{Renk.RESET}\n")

    # Adım 4: Kuyruğu hazırladım ve thread'leri başlattım
    port_kuyrugu = queue.Queue() #First In First Out prensibi ile kuyruk veri yapısını tanımladım
    for p in portlar:
        port_kuyrugu.put(p)    #Daha önce belirlediğim portları sırasıyla kuyruğa ekledim

    sonuclar = []
    kilit = threading.Lock()   #thread lerin lock özelliğini kullandım ki aynı anda 2 thread aynı veri port üzerinde işlem yapamasın
    ilerleme = {"tamamlanan": 0} #ekranda bastırabilmek için ilerleme durumunu tanımladım

    # 5 port için 200 thread açmak saçma olur, port sayısıyla sınırlıyorum
    thread_sayisi = min(args.threads, len(portlar)) or 1  #kaynak tüketimini optimize etmek amacıyla kullanıcının girdiği thread sayısı ile taranacak port sayısından minimum olana göre thread sayısını belirledim ki sisteme yük olmasın
    thread_listesi = []  #her threadi kaydedebilmek için liste tanımladım


    for _ in range(thread_sayisi):
        th = threading.Thread(
            target=worker,  # Yukarıda tanımladığım worker fonksiyonunun adresini kaydettim ki zamanı gelince çalıştırsın.(Bu yüzden worker() yazmadım, hemen çalıştırmasını istemiyorum)
            args=(port_kuyrugu, sonuclar, kilit, hedef_ip, args.timeout, ilerleme, len(portlar)), #Daha sonra çalıştıracağım zaman worker fonksiyonumun parametrelerini thread e kaydettim
            daemon=True,  #Kullanıcı CTRL+C dediğinde programımın sonlanması ve threadlerin yok edilmesi için belirttiğim bence mecburi bir ayar
        ) #th adında her turda bir thread yarattım yukarıda belirttiğim ayarlarla

        th.start() #Artık şu anda her thread'i çalıştırmaya başlattım bu sayede programımın çalışmasını paralelleştirmiş oldum

        thread_listesi.append(th) #Tüm threadlerin ekleneceği listeye her turda oluşturulan yeni thread'i ekledim


    try:
        for th in thread_listesi:
            th.join()  #thread listemdeki tüm threadlerin çalışması bitene kadar programımı beklettim ve alt satırlara indirmedim

    except KeyboardInterrupt: #Eğer kullanıcı kendi isteğiyle terminalde çıkış yapmak isterse
        print(f"\n{Renk.SARI}[!] Kullanıcı taramayı durdurdu.{Renk.RESET}")
        sys.exit(130)


    # Adım 5: Sonuçları ekrana yazdırmalıyım
    # Daha önce yazdığım sonuclari_yazdir() fonksiyonunu çağırdım,
    # o da açık portları renkli bir tablo halinde gösterecek
    sonuclari_yazdir(args.target, hedef_ip, sonuclar)


if __name__ == "__main__":
    main()
            