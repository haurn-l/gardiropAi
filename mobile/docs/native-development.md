# Android ve iOS geliştirme

Hedef React Native uygulamasıdır. Tarayıcı çıktısı native kabul kontrolünün yerini tutmaz.

## Yerel derleme

Node 24 ve `npm ci` sonrasında:

```sh
npm run ios -- --device
npm run android -- --device
```

iOS için Xcode, CocoaPods ve kurulu bir iOS simülatör runtime'ı gerekir.
Android için SDK, çalışan emülatör ve JDK 21 kullanın. `JAVA_HOME` ile JDK'yı,
`ANDROID_HOME` ile SDK yolunu kendi makinenize göre ayarlayın; kişisel yolları commit etmeyin.

Performans kontrolü, geliştirme sunucusuna ihtiyaç duymayan release uygulamasıyla yapılır:

```sh
npm run ios -- --device --configuration Release --no-bundler
npm run android -- --device --variant release --no-bundler
```

Bu iOS komutu seçilen simülatöre uygulama üretir; App Store'a yüklenecek imzalı
paket değildir. Android yerel release ayarları da mağaza dağıtımının yerine geçmez.
İmzalama bilgileri ve anahtar dosyaları repoya girmez.

`ios/` ve `android/` Expo tarafından üretilir ve Git'e eklenmez. Kalıcı native
ayarları `app.json` ve config plugin'leri üzerinden yönetin. CocoaPods klasör yolundaki
Türkçe karakterlerde kodlama hatası verirse projeyi ASCII karakterli bir çalışma
klasörüne kopyalayıp orada derleyin. Sadece sembolik bağlantı yeterli olmayabilir.

## Kontroller

`npm run check` tipleri, lint'i, iş mantığını ve 150 satır sınırını denetler.
CI iki platformun JavaScript paketlerini üretir; Xcode/Gradle derlemesi veya
simülatör kabulü yaptığı anlamına gelmez. Ekranlar gerçek native derlemede açılmalı;
Android sistem geri tuşu, iOS geri hareketi, güvenli alanlar, klavye, izin reddi
ve farklı ekran boyları kontrol edilmelidir.

## ASUS sunucusuyla mobil kabul

Geliştirme makinesinin ASUS’a ağ üzerinden erişebildiğini doğrulayın. Demo
gardırobunun adresini ve profil/kombin uçlarında kullanılan kullanıcı kimliğini
Git’in yok saydığı `mobile/.env.local` dosyasına yazın.

```dotenv
EXPO_PUBLIC_API_URL=http://ASUS_IP:8080
EXPO_PUBLIC_USER_ID=DEMO_USER_ID
EXPO_PUBLIC_CHAT_DEMO=0
```

Sunum telefonunun hotspot’unda ASUS farklı bir IP alırsa o IP ile yeniden
derleyin. Android config plugin’i yerel HTTP iznini derleme sırasında bu adrese
verir. Model servislerinin API anahtarları Spring Boot tarafında kalır.
Kombin denemesi için demo gardırobunda model analizinden geçmiş temiz parçalar bulunmalı.

1. Kıyafet eklemeden **Ön ve arka · AI analizi** seçin. Ön fotoğrafı çekin,
   ardından arka fotoğrafı yükleyin. İki sonuç görseli açılınca bir etiketi değiştirip kaydedin.
2. Sohbetten bir kombin isteyin. Yanıtı, varsa **Demo hava durumu** etiketini
   ve taslağı kontrol edip **Kombini Kaydet** ile geçmişte açın.
3. Bu kombine ait bir test kıyafetini gardıroptan silin. Kombin detayında yuvası
   **Silinmiş Kıyafet** olarak kalmalı. Son kontrolü sunum telefonunda tekrarlayın.
