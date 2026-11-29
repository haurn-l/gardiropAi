# AI servisleri: ekip ve kod ajanları için devir notu

Bu belge 29 Kasım 2026 tarihindeki AI kaynak teslimini açıklar. Kapsam
`clothing_pipeline/` ve `llm/` dizinleridir. Spring, PostgreSQL ve mobil uygulama
bu değişiklikte düzenlenmez. Servislerin yerel olarak doğrulanması, mevcut Spring
istemcisinin bu sözleşmeyi uyguladığı veya APK uçtan uca testinin geçtiği anlamına gelmez.

## Önce hangi dosyaları okuyalım?

1. Bu belge: mimari, sınırlar ve teslim kapsamı.
2. [Sohbet README](llm/README.md): etkin model profili ve hazırlama sırası.
3. [Sohbet HTTP sözleşmesi](llm/HTTP_KULLANIM.txt): alanlar, devam istekleri ve hatalar.
4. [Görüntü kategori açıklaması](clothing_pipeline/README.md).
5. Kesin alan ve doğrulamalar için sohbet
   [http_contracts.py](llm/src/gardirop_ai_outfits/http_contracts.py),
   [http_api.py](llm/src/gardirop_ai_outfits/http_api.py) ve görüntü
   [api_contracts.py](clothing_pipeline/src/gardirop_ai_clothing/api_contracts.py),
   `api_jobs.py`, `api_results.py`, `api_controls.py`.

Çalışan servisin OpenAPI çıktısı gerçek HTTP alanlarını gösterir. Tarihsel deney
notlarını güncel profil yerine kullanmayın. Model dosyaları bulunmayan temiz bir
clone, kaynak kodu ve çekirdek testlerini içerir; hazır GPU kurulumu değildir.

## Kullanıcı akışı ve servis sınırları

```text
Ön fotoğraf → görüntü işi oluştur → ön görünüm hemen işlenir
Arka fotoğraf → aynı işe ekle → READY
  → aynı sonuç sürümünden etiketler + iki beyaz WebP + 1536D embedding

Kullanıcı mesajı + hava + backend'in önceden filtrelediği kıyafetler
  → sohbet servisi: doğrulama ve özellik önbelleği
  → Marqo metin sorgusu + graph/kart kuralları ile RAG adayları
  → text-conditioned outfit modeli ile geçerli aday seçimi
  → Qwen ile doğal açıklama ve kısa sohbet başlığı
  → seçilen itemId/görsel referansları + açıklama + başlık + oturum sürümü
```

AI SQL'e bağlanmaz, kullanıcı hesabı/favori/kalıcı sohbet veya kıyafet kaydı tutmaz.
Sohbette tüm dolabı istemez; her istekte verilen hava durumuna uygun listeyi kullanır.
Bu listede olmayan bir ürün üretmez. Model servisleri startup sırasında yüklenip
ısıtılır; her kullanıcı isteğinde yeniden yüklenmez. Her servis tek worker ile açılır.

## Görüntü servisi — varsayılan 127.0.0.1:8001

İş uçlarında `X-API-Key` kullanılır. Anahtar yerel `configs/api_key.local`
dosyasında 0600 izinlidir; paylaşılacak kaynaklarda bulunmaz. Sağlık uçları
anahtarsızdır. İstek gövdeleri ve yanıtların ayrıntıları OpenAPI/testlerde bulunur.

| Yöntem | Yol | İşlev |
|---|---|---|
| GET | `/health/live` | Süreç/worker canlılığı; model hazırlığı garantisi değildir |
| GET | `/health/ready` | Isıtılmış modellerin gerçek hazır olma durumu |
| GET | `/v1/clothing/taxonomy` | Ana kategoriler ve öğrenilmiş alt tür kapsamı |
| POST | `/v1/clothing/jobs` | FRONT yükleyip geçici iş başlatma |
| PUT | `/v1/clothing/jobs/{job_id}/views/{view}` | Aynı işe BACK ekleme veya görünüm güncelleme |
| GET | `/v1/clothing/jobs/{job_id}` | İş durumu ve geçerli sonuç sürümü |
| GET | `/v1/clothing/jobs/{job_id}/results/{revision}` | Sürüme bağlı sonuç metaverisi |
| GET | `/v1/clothing/jobs/{job_id}/results/{revision}/images/{view}` | FRONT/BACK beyaz zeminli kayıpsız RGB WebP |
| GET | `/v1/clothing/jobs/{job_id}/results/{revision}/embedding` | Aynı sonuç sürümünün embedding verisi |
| PATCH | `/v1/clothing/jobs/{job_id}/category` | Beklenen sürümle ana kategori değişikliği |
| POST | `/v1/clothing/jobs/{job_id}/retry` | Yalnız tekrar denenebilir başarısız aşama |
| DELETE | `/v1/clothing/jobs/{job_id}` | `expectedRevision` sorgu alanıyla geçici işi iptal |

FRONT/BACK aynı `jobId` altında tutulur. İlk POST aynı `Idempotency-Key` ve içerikle
tekrarlandığında aynı işi döndürür. `READY` sonrasında metadata, iki görsel ve
embedding aynı `revision` üzerinden alınır; eski/iptal edilmiş sonuç reddedilir.
Görüntü iş deposu geçicidir; sonuç URL'leri kalıcı uygulama depolaması değildir.

### Beş ana kategori, yirmi öğrenilmiş alt tür

| Görüntü kodu | Sohbet rolü | Öğrenilmiş alt tür |
|---|---|---|
| UST_GIYIM | upper | Var |
| ALT_GIYIM | lower | Var |
| DIS_GIYIM | outer | Var |
| AYAKKABI | shoes | Henüz yok |
| AKSESUAR | accessory | Henüz yok |

`mainCategoryVersion=wardrobe5-v1`; orijinal alt tür taksonomisi
`taxonomyVersion=clothing20-v1` olarak kalır. Mevcut 20 sınıflı LR yeniden
eğitilmedi; eski classId ve model hash'leri korunur. Ayakkabı/aksesuarın ana
kategorisi istekteki değerdir; `subCategory=null`, alt tür sayısı 0 ve
`subtypeInferenceAvailable=false` döner. Bunlar için sahte alt tür/güven üretilmez.
Temizleme ve iki görünüm embedding akışı bu kategorilerde de kullanılır;
ayakkabı/aksesuar temizleme kalitesi için geniş veri kümesi doğrulaması yapılmadı.

Embedding Marqo FashionSigLIP ile görünüm başına 768D'dir. İki görünümün ayrı
birim vektörleri FRONT, BACK sırasıyla birleştirilip `sqrt(2)` ile bölünür:
`concat(unit(front), unit(back))/sqrt(2)`. Rastgele 1536D vektör bu sözleşmenin
yerine kullanılamaz.

## Sohbet servisi — varsayılan 127.0.0.1:8002

`GET /health/live` anahtarsızdır. `GET /health/ready`, `POST /v1/chat`,
`GET /openapi.json` ve `/docs` Bearer servis anahtarı gerektirir.
`POST /v1/chat` ayrıca `Idempotency-Key` ister ve senkron tek 200 sonuç verir.
Anahtar `llm/configs/chat_key.local` içindedir; mobil kullanıcı JWT'si değildir.
Gerçek anahtarları belgelere veya loglara eklemeyin.

### Aldığımız veri

- `userId`, `message`, `action`; yeni sohbette `sessionId=null`.
- Devamda `sessionId` ve son yanıttaki `revision` değerinden `expectedRevision`.
- `weather`: `temperatureC`, `condition`; isteğe bağlı saat dilimli `observedAt`.
- `wardrobeRevision` ve en fazla 300 adet, backend tarafından önceden hava
  durumuna göre elenmiş `clothes` kaydı. Güncel hava/liste devam isteklerinde de gelir.
- Her kıyafette `itemId`, beş rolden `category`, embedding/revision/representation,
  `images.FRONT`; BACK varsa korunur. Bilinen alt tür, başlık, açıklama, renk,
  materyal/kalıp/ısıl ağırlık gibi özellikler ayrıca verilebilir.
- Aksesuarda `accessoryType=watch|belt|hat|other` zorunludur. Bilinmeyen
  materyal, rahatlık veya ısıl özellikler varsayımla doldurulmaz.

`embeddingRepresentation` ya `unit_mean768-v1` ya `unit_pair1536-v1` olur.
Marqo sürümü hazır profilde `c56244cc94f92419e8369fa71efdaf403b124ce8` olarak
sabitlidir. Farklı encoder'ın vektörünü aynı alan adıyla göndermeyin.

Görsel referansı `{url, sha256?}` biçimindedir. FRONT gerçek model özellikleri
için indirilir; yalnız URL/metaveri ile seçim yapıldığı varsayılmamalıdır.
`allowed_image_origins` yerel servis ayarında açıkça tanımlanır; varsayılan
`http://127.0.0.1:8080` olur. Yönlendirmeler izlenmez, boyut/piksel sınırları vardır.
Mobil JWT ile korunan bir adres otomatik erişilebilir sayılmaz. Aynı içeriğin
doğru SHA256'sı özellik önbelleğini hızlandırır. Seçilen kayıtlardaki bütün
FRONT/BACK referansları yanıta geri konur.

### Döndürdüğümüz veri ve devam işlemleri

`sessionId`, `revision`, `status`, `outfit.items[{itemId,category,images}]`,
`explanation`, `tips`, `conversationTitle`, `conversationTitleSource`,
`lockedItemIds`, `narrationStatus`, `wardrobeRevision`, `replayed` ve süre/teşhis
alanları gelir. Tam şema `ChatResponse` içindedir.

`conversationTitle` açıklamayla aynı model çağrısında üretilen kısa Türkçe
başlıktır. İlk başarılı başlık oturum boyunca korunur; parça değiştirme başlığı
değiştirmez. `conversationTitleSource=model|fallback` kaynağı bildirir.
Qwen model metnindeki `Başlık:` satırı kullanıcı açıklamasından ayrılır.
`tips=[]`; sıradan tavsiyeler için ayrı bir bölüm üretilmez. Başlık/sohbet/favori
kaydetme ve uygulama ekranı AI servisinin görevi değildir.

İşlemler: `CREATE_OUTFIT`, `UPDATE_GOAL`, `REPLACE_ITEM`, `LOCK_ITEM`,
`UNLOCK_ITEM`, `EXPLAIN_OUTFIT`. Parça işlemlerinde `targetItemId` gerekir.
İlk amaç ve kilitler takip edilir. Katalog/hava değişimlerinin hangi işlemle
kabul edildiği HTTP belgesinde açıklanır; kilitli ürünün kaybolması 409'dur.

Oturumlar tek süreç belleğindedir: TTL 30 dakika, kapasite 128; restart sonrası
kalıcı sohbet geçmişinden otomatik yeniden kurulmaz. Aynı idempotency anahtarı
aynı içerikle TTL içinde aynı yanıtı verir; farklı içerik 409'dur. Model yürütümü
meşgulse ek istek 503 alır; sınırsız kuyruk veya çok kullanıcılı yük garantisi yoktur.
Hatalarda gövdenin `code` ve `message` alanlarını inceleyin. 401 kimlik,
404 oturum, 409 çakışma, 413 boyut, 422 doğrulama, 502 görsel erişimi,
503 hazırlık/kapasite, 500 beklenmeyen çalışma hatasını bildirir.

## RAG, context, harness ve model seçimi

RAG vektör tarafında Marqo sorgu/kıyafet benzerliğini, graph tarafında parça
düğümleri ve koşullu uyum ilişkilerini kullanır. 40 onaylı stil kartı kural
eşlemeleri ve karar bağlamında korunur. Sadece ikili uyum değil, tüm kombin
kısıtları da denetlenir. Küçük uzaylarda tam, büyük uzaylarda bütçeli arama
yapılır; arama bütçesi tükenirse sonuç açıkça bildirilir.

Üst/alt/dış/ayakkabıdan en fazla bir; saat/kemer/şapkadan her alt tür için en
fazla bir seçilir. Pantolon/jean kemer gerektirir; şıklık vurgusunda saat,
baseball cap yerine kasket veya şapkasız seçenek uygulanır. Soğuk/şık bağlamda
ağır dış giyim, şort-ceket ve eşofman-blazer/kaban kuralları değerlendirilir.
Gerekli parça yoksa kurallar sessizce gevşetilmez.

Geçerli adayları seçen etkin sağlayıcı **text-conditioned outfit** modelidir.
Laya, fine-tuning ve diğer modeller araştırma kodunda bulunur; etkin seçim
sağlayıcısıyla karıştırılmamalıdır. Qwen seçim yapmaz: kaynaklı anlatım planını
doğal Türkçeye çevirir. Çıktı doğrulanır; başarısız üretim `FALLBACK` olarak
görünür ve gerçek model üretimi diye raporlanmaz.

## Çalıştırma ve yerel bağımlılıklar

Görüntü ortamı Python 3.12/CUDA/Torch ve doğrulanmış yerel model dosyalarını
gerektirir. Mevcut ASUS'ta hazırlanan dizinler korunmalıdır. Kaynak ağacını
güncellemek için `.venv`, `.venv-trt`, `.runtime`, yerel anahtar veya model
dizinlerini silmeyin. Bunlar Git'te bulunmaz.

Hazır ASUS üzerinde, ayrı terminallerde ve her birinde doğru dizinden:

```sh
# Görüntü: önce anahtarın mevcut olduğunu doğrulayan hazırlayıcı, sonra sunucu
cd ai_service/clothing_pipeline
make api-key UV="uv --offline"
make api UV="uv --offline"

# Hazır TensorRT motoru kullanılacaksa yukarıdaki make api yerine:
# make api-trt-lean TRT_RUN="<doğrulanmış mutlak tensorrt_compare dizini>"

# Sohbet: mevcut yerel Q4 profilini kullanır
cd ai_service/llm
make chat-api
```

Yukarıdaki `cd` yolları depo köküne göredir; ikinci sunucu ayrı terminalden açılır.
`make api` ile `make api-trt-lean` aynı portta birlikte çalıştırılmaz. Sunucuları
sunumdan önce açın, `/health/ready` hazır olduktan sonra isteğe başlayın.

Yeni makinede sohbet hazırlama sırası [README](llm/README.md) içindedir:
çekirdek ortam → görüntü/model ortamı → doğrulanmış native outfit/Marqo varlıkları
ve `outfit_demo.local.json` → narrator hazırlığı → chat hazırlığı → GGUF/CUDA
hazırlığı → Q4 yerel profil seçimi. Bu sıra tüm lisanslı ağırlıkları otomatik
sağlamaz. `configs/runtime.example.json` yalnız şablondur. Yerel yolları mutlak
yollara ve doğrulanmış hash'lere dönüştürmeden gerçek servis açılamaz.

Kabul edilen sohbet profili Marqo CUDA FP16 sorgu, CPU outfit puanlayıcı ve
Qwen3.5-0.8B Q4_K_M CUDA llama-cpp-python 0.3.38'dir. Narrator ayrı süreç/ortamda
çalışır; CUDA kütüphanelerini Torch ortamına rastgele kurmayın. GPU yokluğu
gizlice CPU profiline düşürülmez. ONNX/TensorRT sohbet hızlandırıcıları deney
seçenekleridir; etkin Q4 hazırlığı bunları zorunlu kılmaz. Görüntü tarafındaki
doğrulanmış TensorRT motoru ise ayrı, isteğe bağlı çalışma yoludur.

## Testler, ölçümler ve kalan doğrulama

Teslim öncesi yalnız paylaşılabilir kaynakların temiz kopyasında: görüntü
666 test, model bağımlılıklarıyla sohbet 286 test geçti; toplam 952. Hafif
çekirdek ortamında ayrıca 264 geçti/4 atlandı. Ruff ve biçim denetimleri geçti,
40 kartın onaylı metin bütünlüğü doğrulandı. Model dosyası olmayan bir ortamda
atlanmış HTTP/model testini GPU kabulü olarak saymayın.

```sh
cd ai_service/clothing_pipeline
make check UV="uv --offline"
make api-check UV="uv --offline"

# Ayrı terminal veya yeniden depo kökünden:
cd ai_service/llm
uv sync --frozen
make check
make check-http
make smoke-core
make smoke-context
make smoke-graph
make smoke-narration
```

Gerçek modellerle `make smoke-chat REPEATS=1` yerel HTTP kabulünü çalıştırır;
yerel örnek gardrop/varlıkları gerektirir. `make natural-gpu-report
PYTHON="./.venv/bin/python" REPEATS=3` hazırlanmış ASUS'ta birlikte çalışma
ölçümüdür; yeni bir makinede modelsiz smoke yerine geçmez.

Başlık eklenmeden önceki iki sabit senaryoda sohbet HTTP ortalaması yaklaşık
999 ms, örnekler 937–1072 ms idi. Görüntü servisi bellekteyken örneklenen toplam
cihaz VRAM'i 4047 MiB (~3.95 GiB) idi. Önceden ölçülmüş görüntü akışında BACK
isteği başlangıcından READY gözlemine yaklaşık 542 ms, BACK kabulünden bütün
indirmelere 585 ms görüldü. Bunlar farklı kapsamlı yerel ölçümlerdir; birbirine
eklenip mobil uçtan uca süre diye sunulamaz.

Sohbet başlığı sonradan eklendi: gerçek Q4 CPU HTTP testi geçti, **başlıklı GPU
süresi henüz yeniden ölçülmedi**. Yukarıdaki GPU sürelerini yeni başlıklı profil
için kesin sonuç diye kullanmayın. VRAM değeri örneklenen cihaz belleğidir,
gerçek startup/çıkarım tepe tahsisi değildir. Görüntü ardından sohbet testi
ardışık yapılmıştır; eşzamanlı iki modelin throughput testi değildir.
Spring/APK/hotspot süresi, tüm gardroplarda estetik başarı ve her isteğin
1 saniye altında kalması bu teslimde doğrulanmış değildir.

## Git ve sonraki değişikliklerde dikkat

Ağırlıklar, runtime/venv'ler, kişisel görseller, deney notebook/çıktıları,
veritabanları, arşivler ve `.local` ayarlar ignore edilir. Kilit dosyaları,
testler, kartlar ve üçüncü taraf lisansları paylaşılır. Orijinal küçük
sınıflandırıcı/prototip NPZ dosyaları bilerek takiptedir; toplu silmeyin.
Ignore edilen bir sır zaten takipteyse ignore tek başına korumaz; index'i de
inceleyin. Teslimde aday kaynaklarda anahtar deseni taraması ve ignore matrisi
kontrol edildi; tam Git geçmişi için bağımsız sır taraması yapıldığı iddia edilmez.

Sonraki kod ajanı önce güncel `main` ve çalışma ağacını kontrol etsin. Bu teslimi
entegre etmek için mobil/backend kodunu eski feature dalıyla değiştirmesin.
AI alanlarının backend DTO'larına aktarılması ve gerçek istemciyle kabul testi
ayrı doğrulanmalıdır; bu belge backend entegrasyonunun bittiğini söylemez.
