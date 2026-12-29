# 🔊 Hoparlör Ses Ayarı

Logitech **Z607 5.1** ve diğer hoparlörlerin için Windows ekolayzırı: bas, tiz, vokal, müzik türü hazırları
(Pop, R&B, Caz, Türkü, Arabesk, Rock, Film…), 5.1 kanal düzeyleri (subwoofer, merkez, arka) ve 10 bantlı ekolayzır.
En üstten hangi hoparlörün ayarlanacağını seçersin; her hoparlör kendi ayarını hatırlar.

Logitech, Z607 için bilgisayarda ekolayzır programı sunmuyor. Bu program ayarı ücretsiz, açık kaynak
[Equalizer APO](https://sourceforge.net/projects/equalizerapo/) ile bütün Windows sesine uygular.

## Kurulum (tek satır)

Başlat menüsüne **PowerShell** yaz, aç, şunu yapıştırıp Enter'a bas:

```powershell
irm https://raw.githubusercontent.com/bdenizkarakoc/Heloo/claude/dazzling-fermi-49dzwq/hoparlor-app/kur.ps1 | iex
```

Kurulum programı:
1. Programı `%LOCALAPPDATA%\HoparlorSesAyari` klasörüne indirir.
2. Masaüstüne ve Başlat menüsüne **Hoparlor Ses Ayari** kısayolu koyar.
3. Equalizer APO yoksa indirip kurulumunu başlatır. Kurulumun sonunda açılan *Configurator* penceresinde
   Z607'nin bağlı olduğu çıkışı (**Hoparlörler / Speakers**) işaretle ve bilgisayarı **yeniden başlat**.
4. Programı açar.

Güncellemek için aynı satırı yeniden çalıştır. Kaldırmak için:
`powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\HoparlorSesAyari\kur.ps1" -Kaldir`
(ya da `kur.ps1` dosyasını indirip `-Kaldir` ile çalıştır).

## Kullanım

- **⭐ En iyi ayarlar** (sarı çerçeveli): *Z607 için en iyi* (Z607'de önerilen; sıkı bas, kutu sesi azaltılmış, net vokal),
  *Referans (stüdyo)*, *Dengeli canlı*, *Vokal netliği*, *Kısık seste dolgun*, *Derin bas (sinema)*, *Sıcak / yumuşak*,
  *Parlak / detaylı*. Hoparlör türüne uygun olanda **✓ önerilen** yazar; düğmenin üzerine gelince ne yaptığı görünür.
- **Müzik türleri:** Pop, Rock, R&B, Hip-hop, Trap, Caz, Klasik, Türkü, Halay, Arabesk, Elektronik, Akustik, Lo-fi, Canlı konser…
- Program açılırken bir kez yönetici izni ister (Equalizer APO klasörüne yazmak için) — **Evet** de.
- Her değişiklik anında sese uygulanır; kaydet düğmesi yok.
- Her sürgü **0,5 dB** adımla oynar (sürükle, ok tuşları ya da fare tekerleği); yanındaki kutuya değeri elle de yazabilirsin.
- **Ses gücü:** *Güvenli* (hiç cızırtı yok, yükselttiğin kadar ses kısılır) · *Dengeli* (varsayılan, yarısı kadar kısılır) ·
  *Yüksek* (hiç kısılmaz; çok bas açınca yüksek seste bazı şarkılarda bozulma olabilir). *Ses seviyesi* +10 dB'ye kadar açılır.
- Hâlâ kısıksa: **Windows ses ayarları** düğmesi → Hoparlörler → Özellikler → Geliştirmeler → *Ses yüksekliği eşitleme*
  (Loudness Equalization) aç; sesi bozmadan yükseltir.
- 10 bant, Equalizer APO'nun pürüzsüz **GraphicEQ** süzgeciyle uygulanır.
- **Benim ayarlarım:** beğendiğin sesi ayarla → *Ayarımı kaydet* → ad ver (ör. "Akşam keyfi"). Bas, tiz, 10 bant, ses gücü
  ve kanal düzeyleri birlikte kaydedilir; ★ düğmesiyle tek tıkla geri gelir, her hoparlörde kullanılır. Aynı adla
  kaydedersen güncellenir; *Seçili ayarı sil* ile silinir.
- Z607'de Subwoofer/Merkez/Arka sürgüleri için Windows'ta *Ses ayarları → Hoparlörler → Yapılandır → 5.1 Surround* seç.
- Kumandadaki bas düzeyini ortada bırak, ince ayarı buradan yap.
- Ayar yalnızca bilgisayardan çalan seste geçerli; telefondan Bluetooth ile çalarken uygulanmaz.

## Dosyalar

| Dosya | |
|---|---|
| `HoparlorSesAyari.ps1` | Program (WinForms penceresi). UTF-8 **BOM** ile kaydedilmeli (Windows PowerShell 5.1 Türkçe harfler). |
| `kur.ps1` | İndirme/kurulum/kaldırma (yalnız ASCII; `irm … \| iex` ile güvenli). |
| Ayarlar | `%APPDATA%\HelooHoparlor\ayarlar.json` |
| Equalizer APO dosyası | `<EqualizerAPO>\config\heloo-hoparlor.txt` (`config.txt` içinde `Include: heloo-hoparlor.txt`) |

## Ses gelmiyorsa

PowerShell'e yapıştır:

```powershell
irm "https://raw.githubusercontent.com/bdenizkarakoc/Heloo/claude/dazzling-fermi-49dzwq/hoparlor-app/tamir.ps1?v=$(Get-Random)" | iex
```

Ses hizmetlerini başlatır, Equalizer APO'nun hangi çıkışta açık olduğunu gösterir, `config.txt`'yi onarır, istersen ekolayzırı geçici kapatıp düz ses dener ve raporu panoya kopyalar.
