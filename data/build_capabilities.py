# -*- coding: utf-8 -*-
import json

# Her converter ucun: (tool_adi, uzantilar_or_bos, A1-sade izah)
RAW = [
 # ARXIV
 ("zip2john.exe", [".zip"], "ZIP arxivi. .zip faylının şifrəsini yoxlamaq üçün."),
 ("rar2john.exe", [".rar"], "RAR arxivi. .rar faylının şifrəsini yoxlamaq üçün."),
 ("7z2john.pl", [".7z"], "7-Zip arxivi. .7z faylının şifrəsini yoxlamaq üçün."),

 # SENEDLER
 ("pdf2john.pl", [".pdf"], "PDF sənəd. Qorunan PDF faylı üçün."),
 ("office2john.py", [".docx",".xlsx",".pptx",".doc",".xls",".ppt"], "Word/Excel/PowerPoint. Microsoft Office faylı üçün."),
 ("libreoffice2john.py", [".odt",".ods",".odp"], "LibreOffice sənədi (.odt, .ods, .odp) üçün."),
 ("staroffice2john.py", [".sdc",".sdw"], "Köhnə StarOffice sənədləri üçün."),
 ("iwork2john.py", [".pages",".numbers",".key"], "Apple iWork (Pages, Numbers, Keynote) faylı üçün."),
 ("ldif2john.pl", [".ldif"], "LDAP məlumat faylı (.ldif) üçün."),

 # SIFRE MENECERLERI
 ("keepass2john.exe", [".kdbx"], "KeePass şifrə meneceri. .kdbx bazası üçün."),
 ("lastpass2john.py", [], "LastPass şifrə meneceri hesabı üçün."),
 ("bitwarden2john.py", [], "Bitwarden şifrə meneceri hesabı üçün."),
 ("1password2john.py", [], "1Password şifrə meneceri hesabı üçün."),
 ("dashlane2john.py", [], "Dashlane şifrə meneceri hesabı üçün."),
 ("enpass2john.py", [], "Enpass şifrə meneceri bazası üçün."),
 ("pwsafe2john.py", [".psafe3"], "Password Safe proqramı üçün."),
 ("kwallet2john.py", [], "KDE Wallet (Linux şifrə anbarı) üçün."),
 ("keyring2john.py", [], "GNOME Keyring (Linux şifrə anbarı) üçün."),
 ("keychain2john.py", [], "Apple Keychain (macOS şifrə anbarı) üçün."),

 # KRIPTO PUL KISESI
 ("bitcoin2john.py", [".dat"], "Bitcoin pul kisəsi (wallet.dat) üçün."),
 ("ethereum2john.py", [], "Ethereum pul kisəsi üçün."),
 ("electrum2john.py", [], "Electrum Bitcoin pul kisəsi üçün."),
 ("multibit2john.py", [], "MultiBit pul kisəsi üçün."),
 ("blockchain2john.py", [], "Blockchain.com pul kisəsi üçün."),
 ("monero2john.py", [], "Monero (XMR) pul kisəsi üçün."),
 ("bitshares2john.py", [], "BitShares pul kisəsi üçün."),
 ("tezos2john.py", [], "Tezos pul kisəsi üçün."),
 ("neo2john.py", [], "NEO pul kisəsi üçün."),

 # DISK / FULL-DISK SIFRELEME
 ("bitlocker2john.exe", [], "Windows BitLocker ilə şifrələnmiş disk üçün."),
 ("truecrypt2john.py", [], "TrueCrypt şifrəli konteyner üçün."),
 ("diskcryptor2john.py", [], "DiskCryptor şifrəli disk üçün."),
 ("luks2john.py", [], "Linux LUKS şifrəli disk üçün."),
 ("dmg2john.exe", [".dmg"], "Apple macOS disk görüntüsü (.dmg) üçün."),
 ("dmg2john.py", [".dmg"], "Apple macOS disk görüntüsü (.dmg) üçün (python versiya)."),
 ("geli2john.py", [], "FreeBSD GELI şifrəli disk üçün."),
 ("openbsd_softraid2john.py", [], "OpenBSD softraid şifrəli disk üçün."),
 ("vdi2john.pl", [".vdi"], "VirtualBox disk görüntüsü (.vdi) üçün."),
 ("vmx2john.py", [".vmx",".vmdk"], "VMware virtual maşın faylı üçün."),
 ("encfs2john.py", [], "EncFS şifrəli qovluq (Linux) üçün."),
 ("ecryptfs2john.py", [], "eCryptfs şifrəli qovluq (Linux) üçün."),
 ("bestcrypt2john.py", [], "BestCrypt şifrəli konteyner üçün."),
 ("bks2john.py", [".bks"], "Java BouncyCastle açar anbarı (.bks) üçün."),
 ("keystore2john.py", [".jks"], "Java KeyStore (.jks) sertifikat anbarı üçün."),

 # SEBEKE / WIFI / VPN
 ("wpapcap2john.exe", [".pcap",".cap"], "WiFi WPA/WPA2 şəbəkə izləmə faylı (.pcap) üçün."),
 ("hccap2john.exe", [".hccap"], "WiFi handshake faylı (hashcat formatı) üçün."),
 ("hccapx2john.py", [".hccapx"], "WiFi handshake faylı (yeni hashcat formatı) üçün."),
 ("pcap2john.py", [".pcap"], "Ümumi şəbəkə izləmə faylı (.pcap) üçün."),
 ("ikescan2john.py", [], "IKE/VPN skan nəticəsi üçün."),
 ("radius2john.py", [], "RADIUS şəbəkə autentifikasiyası üçün."),
 ("radius2john.pl", [], "RADIUS şəbəkə autentifikasiyası üçün (perl versiya)."),
 ("cisco2john.pl", [], "Cisco cihaz konfiq şifrəsi üçün."),
 ("aruba2john.py", [], "Aruba şəbəkə cihazı şifrəsi üçün."),
 ("sipdump2john.py", [], "SIP (IP telefoniya) autentifikasiyası üçün."),
 ("filezilla2john.py", [".xml"], "FileZilla FTP parolları (sitemanager.xml) üçün."),
 ("network2john.lua", [], "Şəbəkə konfiqurasiya faylı üçün."),

 # SISTEM / OS
 ("mac2john.py", [], "macOS istifadəçi parolu (shadow faylı) üçün."),
 ("mac2john-alt.py", [], "macOS istifadəçi parolu (alternativ versiya)."),
 ("lion2john.pl", [], "macOS Lion versiyası üçün."),
 ("lion2john-alt.pl", [], "macOS Lion versiyası (alternativ)."),
 ("aix2john.pl", [], "IBM AIX əməliyyat sistemi parolu üçün."),
 ("aix2john.py", [], "IBM AIX əməliyyat sistemi parolu üçün (python)."),
 ("androidbackup2john.py", [".ab"], "Android ehtiyat nüsxəsi (.ab faylı) üçün."),
 ("androidfde2john.py", [], "Android disk şifrələməsi (FDE) üçün."),
 ("krb2john.py", [], "Kerberos şəbəkə bileti üçün."),
 ("kirbi2john.py", [".kirbi"], "Kerberos bilet faylı (.kirbi) üçün."),
 ("kdcdump2john.py", [], "Kerberos KDC məlumat dampı üçün."),
 ("ccache2john.py", [], "Kerberos keş faylı üçün."),
 ("ps_token2john.py", [], "PowerShell token faylı üçün."),
 ("racf2john.exe", [], "IBM mainframe RACF parolu üçün."),
 ("cracf2john.py", [], "IBM mainframe RACF parolu üçün (python)."),
 ("known_hosts2john.py", [], "SSH known_hosts faylı üçün."),
 ("htdigest2john.py", [], "Apache veb-server .htdigest parolu üçün."),

 # SSH / SERTIFIKAT / ACIQ ACAR
 ("ssh2john.py", [".pem",".key"], "SSH özəl açarı (id_rsa və s.) üçün."),
 ("putty2john.exe", [".ppk"], "PuTTY SSH açarı (.ppk) üçün."),
 ("pem2john.py", [".pem"], "PEM formatlı sertifikat/açar üçün."),
 ("pfx2john.py", [".pfx",".p12"], "PFX/P12 sertifikat faylı üçün."),
 ("pse2john.py", [".pse"], "SAP PSE sertifikat anbarı üçün."),
 ("openssl2john.py", [], "OpenSSL ilə şifrələnmiş fayl üçün."),
 ("gpg2john.exe", [".gpg",".asc"], "GPG/PGP şifrəli açar üçün."),
 ("sap2john.pl", [], "SAP sistemi parolu üçün."),

 # MESSENGER / EMAIL / BROWSER
 ("mozilla2john.py", [], "Firefox/Thunderbird parol bazası üçün."),
 ("signal2john.py", [], "Signal messenger bazası üçün."),
 ("telegram2john.py", [], "Telegram desktop sessiyası üçün."),
 ("itunes_backup2john.pl", [], "iTunes/iPhone ehtiyat nüsxəsi üçün."),
 ("applenotes2john.py", [], "Apple Notes şifrəli qeydi üçün."),
 ("andotp2john.py", [], "andOTP (2FA tətbiqi) ehtiyat nüsxəsi üçün."),
 ("deepsound2john.py", [], "DeepSound audio-stego faylı üçün."),

 # DIGER / XUSUSI
 ("ansible2john.py", [], "Ansible Vault şifrəli fayl üçün."),
 ("mongodb2john.js", [], "MongoDB verilənlər bazası parolu üçün."),
 ("ejabberd2john.py", [], "ejabberd mesajlaşma server parolu üçün."),
 ("prosody2john.py", [], "Prosody XMPP server parolu üçün."),
 ("lotus2john.py", [], "IBM Lotus Notes parolu üçün."),
 ("money2john.py", [], "Microsoft Money fayl parolu üçün."),
 ("mcafee_epo2john.py", [], "McAfee ePO admin parolu üçün."),
 ("ibmiscanner2john.py", [], "IBM i (AS/400) skaner nəticəsi üçün."),
 ("adxcsouf2john.py", [], "Xüsusi format — az rastlanan."),
 ("aem2john.py", [], "Adobe Experience Manager parolu üçün."),
 ("axcrypt2john.py", [".axx"], "AxCrypt şifrəli fayl (.axx) üçün."),
 ("strip2john.py", [], "STRIP şifrə meneceri üçün."),
 ("sspr2john.py", [], "SSPR (self-service parol sıfırlama) üçün."),
 ("padlock2john.py", [], "Padlock şifrə meneceri üçün."),
 ("uaf2john.exe", [], "FIDO UAF autentifikasiya faylı üçün."),
 ("DPAPImk2john.py", [], "Windows DPAPI master key üçün."),
 ("apex2john.py", [], "APEX bazası üçün."),
 ("pgpdisk2john.py", [], "PGP Disk şifrəli bölmə üçün."),
 ("pgpsda2john.py", [], "PGP Self-Decrypting Archive üçün."),
 ("pgpwde2john.py", [], "PGP Whole Disk Encryption üçün."),
]

CATEGORIES = [
 ("arxiv", "📦 Arxiv faylları", "Zip, Rar, 7z kimi sıxılmış fayllar.",
  ["zip2john.exe","rar2john.exe","7z2john.pl"]),
 ("sened", "📄 Sənədlər", "Word, Excel, PDF, PowerPoint və bənzər fayllar.",
  ["pdf2john.pl","office2john.py","libreoffice2john.py","staroffice2john.py","iwork2john.py","ldif2john.pl"]),
 ("sifre_meneceri", "🔑 Şifrə menecerləri", "Parolları saxlayan proqramlar.",
  ["keepass2john.exe","lastpass2john.py","bitwarden2john.py","1password2john.py","dashlane2john.py","enpass2john.py","pwsafe2john.py","kwallet2john.py","keyring2john.py","keychain2john.py"]),
 ("kripto", "₿ Kripto pul kisələri", "Bitcoin, Ethereum və digər rəqəmsal pul kisələri.",
  ["bitcoin2john.py","ethereum2john.py","electrum2john.py","multibit2john.py","blockchain2john.py","monero2john.py","bitshares2john.py","tezos2john.py","neo2john.py"]),
 ("disk", "💽 Disk şifrələməsi", "Bütöv diskin və ya konteynerin şifrəsi.",
  ["bitlocker2john.exe","truecrypt2john.py","diskcryptor2john.py","luks2john.py","dmg2john.exe","dmg2john.py","geli2john.py","openbsd_softraid2john.py","vdi2john.pl","vmx2john.py","encfs2john.py","ecryptfs2john.py","bestcrypt2john.py","bks2john.py","keystore2john.py"]),
 ("sebeke", "📶 Şəbəkə və WiFi", "WiFi, VPN, router və şəbəkə cihazları.",
  ["wpapcap2john.exe","hccap2john.exe","hccapx2john.py","pcap2john.py","ikescan2john.py","radius2john.py","radius2john.pl","cisco2john.pl","aruba2john.py","sipdump2john.py","filezilla2john.py","network2john.lua"]),
 ("sistem", "🖥️ Əməliyyat sistemi", "Windows, macOS, Linux, Android daxili parolları.",
  ["mac2john.py","mac2john-alt.py","lion2john.pl","lion2john-alt.pl","aix2john.pl","aix2john.py","androidbackup2john.py","androidfde2john.py","krb2john.py","kirbi2john.py","kdcdump2john.py","ccache2john.py","ps_token2john.py","racf2john.exe","cracf2john.py","known_hosts2john.py","htdigest2john.py"]),
 ("ssh_sertifikat", "🔐 SSH və sertifikatlar", "Açarlar, sertifikatlar, imzalar.",
  ["ssh2john.py","putty2john.exe","pem2john.py","pfx2john.py","pse2john.py","openssl2john.py","gpg2john.exe","sap2john.pl"]),
 ("messenger", "💬 Brauzer və mesajlaşma", "Firefox, Signal, Telegram, iPhone ehtiyat nüsxələri.",
  ["mozilla2john.py","signal2john.py","telegram2john.py","itunes_backup2john.pl","applenotes2john.py","andotp2john.py","deepsound2john.py"]),
 ("diger", "🧩 Digər / xüsusi alətlər", "Az rastlanan, xüsusi proqram formatları.",
  ["ansible2john.py","mongodb2john.js","ejabberd2john.py","prosody2john.py","lotus2john.py","money2john.py","mcafee_epo2john.py","ibmiscanner2john.py","adxcsouf2john.py","aem2john.py","axcrypt2john.py","strip2john.py","sspr2john.py","padlock2john.py","uaf2john.exe","DPAPImk2john.py","apex2john.py","pgpdisk2john.py","pgpsda2john.py","pgpwde2john.py"]),
]

lookup = {name: (exts, desc) for name, exts, desc in RAW}

catalog = []
for cat_id, title, cat_desc, tools in CATEGORIES:
    items = []
    for t in tools:
        exts, desc = lookup.get(t, ([], "Xüsusi fayl formatı üçün."))
        items.append({"tool": t, "exts": exts, "desc": desc})
    catalog.append({"id": cat_id, "title": title, "desc": cat_desc, "items": items})

with open("capabilities.json", "w", encoding="utf-8") as f:
    json.dump(catalog, f, ensure_ascii=False, indent=2)

print("OK, kateqoriya sayi:", len(catalog), "cemi alet:", sum(len(c["items"]) for c in catalog))
