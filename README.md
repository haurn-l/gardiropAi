<img src="mobile/assets/app-icon.png" alt="GardıropAI uygulama simgesi" width="88">

# GardıropAI

**GardıropAI**, kıyafetlerini fotoğraflayarak dijital bir gardırop oluşturabileceğin ve kendi parçalarınla Türkçe kombin önerileri alabileceğin bir mobil uygulama. Ön ve arka fotoğrafı analiz ederek kıyafetin kaydını hazırlar. Stil asistanı, sohbetteki isteğini ve İstanbul’un hava durumunu dikkate alarak gardırobundaki uygun parçalardan bir kombin önerir.

[Özellikler](#özellikler) · [Modeller ve AI akışı](#modeller-ve-ai-akışı) · [Mimari](#mimari) · [Yerel kurulum](#yerel-kurulum) · [API](#api) · [Testler](#testler)

## Özellikler

- **Fotoğraftan kıyafet ekleme.** Kameradan veya galeriden ön ve arka fotoğraf yükle. Beyaz arka planlı görselleri ve önerilen etiketleri incele, ayrıntıları düzenle ve parçayı gardırobuna kaydet. Tek fotoğraflı manuel ekleme de kullanılabilir.
- **Gardırop yönetimi.** Kıyafetleri ara, kategoriye veya temizlik durumuna göre filtrele, favorilerini listele ve kayıtları düzenle. Bir parçayı ya da kombini giyildi olarak işaretlediğinde ilgili parçalar kirli olur. Varsayılan olarak üç gün sonra otomatik olarak temiz durumuna dönerler.
- **Türkçe stil sohbeti.** Örneğin “Yağmurlu bir günde işe giderken ne giyebilirim?” diye sor. Asistan seçtiği parçaları bir kombin kartında gösterir ve neden birlikte önerdiğini açıklar. Sohbette isteğini güncelleyebilir, taslakta parçaları değiştirebilir ve seçtiklerini kilitleyebilirsin.
- **Kombin geçmişi.** Sohbetteki güncel taslağı **Kombini Kaydet** ile **Kombinlerim** listesine ekle. Kayıtlı kombinleri favorile, 1–5 arasında puanla veya giyildi olarak işaretle. Gardıroptan kaldırılmış bir parça, kayıtlı kombindeki yerini **Silinmiş Kıyafet** olarak korur. Mobil uygulama, geçmiş sohbetlerdeki öneri kartlarını aynı cihazda yeniden göstermek için saklar.
- **Stil profili.** Profil ekranı seçtiğin stil tercihlerini PostgreSQL’de `JSONB` olarak saklar. Asistan, her öneriyi sohbetteki isteğin ve o anda uygun olan gardırop parçaları üzerinden oluşturur.

## Modeller ve AI akışı

### Fotoğraftan gardırop kaydına

Ön fotoğraf geldiğinde görüntü işi başlar. Arka fotoğraf aynı işe eklenir. İki görünüm hazır olunca servis aynı sonuç sürümüne ait etiketleri, iki işlenmiş görseli ve kıyafetin vektör temsilini (embedding) döndürür. Spring Boot, kullanıcı onayında görselleri yerel dosya deposuna, kaydı ve embedding’i PostgreSQL’e yazıp ilişkilendirir.

| Model veya yöntem | Görevi |
| --- | --- |
| **BiRefNet Dynamic** | Kıyafeti arka plandan ayırır. İşleme hattı her görünümü beyaz zeminli, kayıpsız WebP olarak hazırlar. |
| **Marqo FashionSigLIP** | Ön ve arka fotoğraftan ayrı ayrı 768 boyutlu vektör çıkarır. Birim vektörler ön–arka sırasıyla birleştirilip `√2` ile ölçeklenir ve 1536 boyutlu tek temsil oluşturur. |
| **Kategoriye bağlı lojistik regresyon** | Üst, alt ve dış giyim içinde toplam 20 öğrenilmiş alt türden öneri üretir. |
| **Renk paleti ve Marqo metin prototipleri** | Renk, iki görüntüdeki kıyafet piksellerinden çıkarılır. Mevsim ve baskı önerileri, görsel vektörlerin sabit metin prototipleriyle karşılaştırılmasına dayanır. |

Beş ana kategori `UST_GIYIM`, `ALT_GIYIM`, `DIS_GIYIM`, `AYAKKABI` ve `AKSESUAR`. Ayakkabı ve aksesuarda arka plan işleme ile embedding akışı çalışır. Bu iki kategoride alt tür alanı kullanıcı tarafından doldurulabilir ve AI sonucu `subCategory=null` döner. Ana kategori sözleşmesi `wardrobe5-v1`, öğrenilmiş alt tür taksonomisi `clothing20-v1` sürümündedir. [Görüntü servisi](ai_service/clothing_pipeline/README.md) · [Model manifesti](ai_service/clothing_pipeline/configs/model_manifest.yaml)

### Sohbetten kombin önerisine

1. **Uygun gardırop parçalarından başla.** Spring Boot İstanbul için OpenWeatherMap’ten hava durumunu alır. Veri alınamadığında mobilde **Demo hava durumu** olarak gösterilen değer kullanılır. Servis, temiz ve sıcaklığa uygun parçalar içinden iki yönlü analizden geçmiş, uyumlu embedding’i olan kayıtları sohbete gönderir. Manuel eklenen parçalar gardıropta kullanılabilir. AI önerisi için ilgili parçaları iki yönlü analizden geçirin.
2. **Aday kombinleri oluştur.** RAG katmanı, Marqo’nun metin ve kıyafet vektörlerini, parçalar arası uyum grafını ve 40 onaylı stil kartını kullanır. Kategori sınırları, aksesuar kuralları ve kilitli parçalar dikkate alınır. Uygun kombin bulunamadığında servis bunu yanıtta bildirir.
3. **Kombini seç.** **Text-conditioned outfit** modeli, kullanıcının isteğine göre geçerli kombin adaylarını puanlar. Seçilen parçalar gardıroptaki kayıt kimlikleriyle döner.
4. **Seçimi Türkçe açıkla.** **Qwen3.5-0.8B**, seçilen parçalardan bir açıklama ve aynı çağrıda kısa bir sohbet başlığı üretir. Model anlatımı üretilemezse servis, kurallara dayalı yedek açıklamayı işaretleyerek döndürür. Spring Boot, sonucu doğrular ve sohbeti günceller.

Doğrulanmış yerel sohbet profili, **Marqo CUDA FP16**, **CPU üzerinde text-conditioned outfit** ve **CUDA üzerinde Qwen3.5-0.8B GGUF Q4_K_M** kullanır. Görüntü servisinde PyTorch ile çıkarımın yanında hazırlanmış TensorRT motoru için isteğe bağlı bir çalışma yolu bulunur. [Sohbet servisi](ai_service/llm/README.md) · [AI servisleri ve çalışma profilleri](ai_service/AI_HANDOFF.md)

## Mimari

```mermaid
flowchart LR
    app["Android / iOS<br/>React Native · Expo"]
    server["Spring Boot REST API<br/>Port 8080"]
    db[("PostgreSQL")]
    files[("Yerel fotoğraf deposu")]
    vision["Görüntü analizi<br/>FastAPI · Port 8001"]
    chat["Kombin ve sohbet<br/>FastAPI · Port 8002"]
    weather["OpenWeatherMap<br/>İstanbul"]

    app <--> server
    server <--> db
    server <--> files
    server <--> vision
    server <--> chat
    server --> weather
```

Mobil uygulama Java 21 ve Spring Boot 4.1.1 ile çalışan REST API’ye bağlanır. Spring Data JPA ve Hibernate üzerinden kıyafetleri, profili, sohbet geçmişini ve kayıtlı kombinleri PostgreSQL’de saklayan katman Spring Boot’tur. Python/FastAPI servisleri ayrı süreçlerde çalışır. Görüntü işlerinin geçici durumu görüntü servisinde, model sohbetinin çalışma durumu sohbet servisinin belleğinde tutulur. Sohbet servisi model girdisi olarak kullanılacak kıyafet görsellerini Spring Boot üzerinden okur.

```text
.
├── mobile/                         React Native, Expo Router ve TypeScript
├── src/main/                       Spring Boot REST API ve veri katmanı
├── src/test/                       Backend testleri
├── ai_service/
│   ├── clothing_pipeline/          İki görünümlü analiz, etiketler ve embedding
│   └── llm/                        RAG, kombin seçimi ve Türkçe anlatım
└── .github/workflows/mobile.yml    Mobil CI
```

## Yerel kurulum

**Gereksinimler.** Backend için JDK 21 ve PostgreSQL, mobil için Node.js 24 ve Android SDK veya macOS’ta Xcode. Gerçek model akışı için Python 3.12, `uv`, GNU Make, uygun CUDA ortamı ve model dosyaları gerekir. Kurulumda mobil uygulama ve Spring Boot ayrı terminallerde çalışır. İki AI servisi yalnızca model destekli akışlar için eklenir.

```bash
git clone https://github.com/haurn-l/gardiropAi.git
cd gardiropAi
```

### 1. PostgreSQL ve backend

Yerel PostgreSQL’de `gardirop_ai` veritabanını oluştur. Spring Boot varsayılan olarak `localhost:5432` adresini kullanır ve tabloları JPA üzerinden hazırlar. Aşağıdaki komutları depo kökünde çalıştır.

```powershell
$env:DB_USERNAME = "postgres"
$env:DB_PASSWORD = "<PostgreSQL parolan>"
.\mvnw.cmd spring-boot:run
```

macOS veya Linux’ta aynı ortam değişkenlerini ayarlayıp `./mvnw spring-boot:run` kullan. İlk kurulumda aşağıdaki istekle bir demo profili oluşturabilir, dönen `id` değerini mobil ayarına yazabilirsin. Yerel demo akışında gardırop ve sohbet, veritabanındaki ilk kullanıcıyı kullanır.

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8080/api/v1/users/register' `
  -ContentType 'application/json' -Body '{"username":"demo"}'
```

### 2. AI servisleri

Yeni bir görüntü ortamında `ai_service/clothing_pipeline` içinden aşağıdaki komutları sırayla çalıştır. Hazırlık adımları sabit sürümlü ağırlıkları ve etiket prototiplerini yerelde hazırlar.

```bash
uv sync --frozen --python 3.12
make models-prepare
make attributes-prepare
make api-key
make api
```

Sohbet için [sohbet servisi kurulum adımlarını](ai_service/llm/README.md#yerel-gerçek-servis) tamamla. Outfit modelinin checkpoint ve encoder dosyaları ayrıca edinilir. Yerel çalışma ayarları hazır olduğunda ayrı terminalde `ai_service/llm` dizininden `make chat-api` çalıştır.

Spring Boot sürecinde görüntü ve sohbet anahtarlarını ilgili servislerin yerel anahtar dosyalarındaki değerlerle eşleştir. Bu değişkenleri eklediğinde Spring Boot’u yeniden başlat. [AI servislerinin yerel ayarları](ai_service/AI_HANDOFF.md#çalıştırma-ve-yerel-bağımlılıklar)

| Backend ortam değişkeni | Değer veya varsayılan |
| --- | --- |
| `GARDIROP_VISION_API_KEY` | Görüntü servisinin `configs/api_key.local` anahtarı |
| `GARDIROP_CHAT_API_KEY` | Sohbet servisinin `configs/chat_key.local` anahtarı |
| `GARDIROP_VISION_BASE_URL` | `http://127.0.0.1:8001` |
| `GARDIROP_CHAT_BASE_URL` | `http://127.0.0.1:8002` |
| `GARDIROP_CHAT_IMAGE_ORIGIN` | `http://127.0.0.1:8080`. Sohbet ayarındaki `allowed_image_origins` ile eşleşmeli. |
| `GARDIROP_WEATHER_API_KEY` | Canlı İstanbul hava durumu için isteğe bağlı OpenWeatherMap anahtarı |
| `GARDIROP_PHOTO_DIR` | Varsayılan olarak kullanıcı dizini altında `.gardiropai/photos` |

İki serviste de `GET /health/ready` ile model hazırlığını kontrol et. Sohbet servisi bu istek için de Bearer servis anahtarı ister. Anahtarlar ve model ağırlıkları yerel çalışma ortamında tutulur.

### 3. Mobil uygulama

[Örnek ortam dosyasını](mobile/.env.example) `mobile/.env.local` adıyla kopyala. Android emülatörü için aşağıdaki adresi, fiziksel telefon için Spring Boot makinesinin yerel ağ IP’sini, iOS simülatörü için `http://localhost:8080` adresini kullan. Kullanıcı numarasını kendi demo kaydındaki `id` ile değiştir.

```dotenv
EXPO_PUBLIC_API_URL=http://10.0.2.2:8080
EXPO_PUBLIC_USER_ID=1
EXPO_PUBLIC_CHAT_DEMO=0
```

```bash
cd mobile
npm ci
npm run android -- --device
# macOS üzerinde iOS için
npm run ios -- --device
```

İlk uçtan uca denemede **Ön ve arka · AI analizi** ile parçaları ekle, ardından **Sohbetler** ekranından kombin iste ve öneriyi **Kombini Kaydet** ile kaydet. [Native geliştirme ve cihazda deneme](mobile/docs/native-development.md)

## API

| Servis | Başlıca uçlar |
| --- | --- |
| Spring Boot · Gardırop | `GET /api/clothes/all`, `POST /api/clothes/add`, `POST /api/clothes/photo-drafts` |
| Spring Boot · İki yönlü analiz | `POST /api/clothes/vision-drafts/start`, `PUT /api/clothes/vision-drafts/{id}/views/{view}`, `GET /api/clothes/vision-drafts/{id}`, `POST /api/clothes/vision-drafts/{id}/confirm` |
| Spring Boot · Sohbet | `POST /api/v1/chats/start`, `GET /api/v1/chats/all`, `GET /api/v1/chats/{id}`, `POST /api/v1/chats/{id}/turns`, `PUT /api/v1/chats/{id}/draft`, `POST /api/v1/chats/{id}/draft/confirm` |
| Spring Boot · Kombinler ve profil | `GET /api/v1/combines/user/{userId}`, `GET /api/v1/users/{userId}`, `PUT /api/v1/users/{userId}/style` |
| Görüntü AI · `X-API-Key` | `POST /v1/clothing/jobs`, `PUT /v1/clothing/jobs/{job_id}/views/{view}`, `GET /v1/clothing/taxonomy` |
| Sohbet AI · Bearer | `POST /v1/chat` ve `Idempotency-Key` başlığı |

[Sohbet HTTP sözleşmesi](ai_service/llm/HTTP_KULLANIM.txt) · [Görüntü HTTP uçları](ai_service/AI_HANDOFF.md)

## Testler

| Katman | Kontrol |
| --- | --- |
| Backend | PostgreSQL çalışırken depo kökünde `./mvnw test` veya Windows’ta `.\mvnw.cmd test`. Gardırop, fotoğraf, sohbet, hava durumu ve JSONB senaryoları. |
| Mobil | `mobile/` içinde `npm run check`. GitHub Actions ayrıca Android ve iOS JavaScript paketlerini üretir. |
| Görüntü | `ai_service/clothing_pipeline/` içinde `make check` ve `make api-check`. |
| Sohbet | `ai_service/llm/` içinde model ağırlıkları olmadan `uv sync --frozen` ve `make check`. Hazır model ortamında `make check-http` ve `make smoke-chat REPEATS=1`. |

[Mobil CI](.github/workflows/mobile.yml) · [AI testleri ve ölçüm koşulları](ai_service/AI_HANDOFF.md#testler-ölçümler-ve-kalan-doğrulama)

## Geliştirici kaynakları

- [Mobil mimari](mobile/docs/architecture.md) ve [Android/iOS geliştirme](mobile/docs/native-development.md)
- [Spring Boot yapılandırması](src/main/resources/application.properties) ve [REST controller’ları](src/main/java/com/gardiropai/backend/controller)
- [Görüntü modeli manifesti](ai_service/clothing_pipeline/configs/model_manifest.yaml), [kombin seçici ayarı](ai_service/llm/configs/decision_model.json) ve [anlatım modeli ayarı](ai_service/llm/configs/narrator.json)
- [Mobil lisans bildirimi](mobile/LICENSE), [kombin modelinin üçüncü taraf lisansı](ai_service/llm/third_party/text_conditioned_outfit_LICENSE) ve [kod sahipleri](CODEOWNERS)
