# GardropAI: kombin ve sohbet AI servisi

Bu dizin kullanıcıya ait, hava durumuna göre önceden filtrelenmiş kıyafetlerden
kombin seçen RAG/context/harness çekirdeğini ve yerel HTTP servisini içerir.
Veritabanına bağlanmaz; backend'in gönderdiği kayıtlarla çalışır.

Ekip ve kod ajanları için iki servisin ortak kapsamı, HTTP eşlemeleri ve teslim
notları [AI_HANDOFF.md](../AI_HANDOFF.md) içindedir.

## Güncel akış

1. Backend `POST /v1/chat` ile mesaj, hava durumu ve filtrelenmiş kıyafetleri verir.
2. Marqo metin sorguları, kıyafet vektörleri ve 40 onaylı stil kartından oluşturulan
   ağırlıklı graph ile adaylar bulunur. Kilitler, dışlamalar, kategori ve aksesuar
   sınırları her adayda denetlenir; bilinmeyen özellikler uydurulmaz.
3. Text-conditioned outfit modeli geçerli adayları puanlar. Seçim Laya değildir;
   Laya ve fine-tuning kodları araştırma sağlayıcıları olarak durur.
4. Qwen3.5-0.8B seçilmiş parçaların kaynaklı açıklama planını düzenler ve **aynı
   model çağrısında** kısa Türkçe sohbet başlığı üretir. Kıyafet seçimini değiştirmez.
5. Yanıt seçilen kayıt kimlikleri/görsel referansları, açıklama, başlık ve oturum
   sürümünü içerir. Ayrı sıradan tavsiye üretilmez; `tips` alanı `[]` döner.

İlk başarılı model başlığı aynı oturumda korunur; kilitleme ve parça değiştirme
konuşmayı yeniden adlandırmaz. Başlık ilk sonuçla birlikte kaydedilebilir.
Başlık alanları: `conversationTitle` ve `conversationTitleSource` (`model` veya
`fallback`). Model başarısızsa açıklama ve başlık kaynaklı fallback olarak açıkça
etiketlenir. AI sohbeti/favoriyi kalıcı veritabanına kaydetmez.

Beş kategori iki AI servisi arasında şu şekilde eşleşir:

| Görüntü API kodu | Sohbet rolü |
|---|---|
| UST_GIYIM | upper |
| ALT_GIYIM | lower |
| DIS_GIYIM | outer |
| AYAKKABI | shoes |
| AKSESUAR | accessory |

Görüntü servisinde beş ana kategori kabul edilir. Orijinal alt tür sınıflandırıcısı
üst/alt/dış için 20 etiket içerir; ayakkabı/aksesuar alt türleri henüz eğitilmediğinden
bu iki kategoride `subCategory=null` döner. Temizleme ve 768+768=1536 embedding
akışı çalışır. `/v1/clothing/taxonomy` bu kapsamı açıkça bildirir.

## Kaynaklar ve kontroller

- `src/gardirop_ai_outfits/`: çekirdek, model adaptörleri ve HTTP kodu.
- `knowledge/`: 40 onaylı kart, kaynak referansları ve koşullu kural eşlemeleri.
- `prompts/`: açıklama/başlık ve karar bağlamı şablonları.
- `configs/`: paylaşılabilir şablonlar ve sabit model sürüm/hash bilgileri.
- `scripts/`, `tests/`: hazırlama, kabul/ölçüm komutları ve testler.
- `uv.lock`, `configs/narrator_runtime.lock`: paylaşılması gereken bağımlılık kilitleri.
- `third_party/`, `native_text_LICENSE.txt`: korunması gereken üçüncü taraf lisansları.

Model yüklemeden çekirdek kurulum ve test:

```sh
cd ai_service/llm
uv sync --frozen
make check
make smoke-core
make smoke-context
make smoke-graph
make smoke-narration
```

Bu çekirdek testler semantik moda kalitesini veya GPU performansını ölçmez.
HTTP/model adaptörü testleri için hazırlanmış görüntü Python ortamıyla
`make check-http` çalıştırılır. CI için model paketleri yoksa ilgili testler
explicit olarak atlanır; gerçek GPU testi geçmiş sayılmaz.

## Yerel gerçek servis

Kabul edilen ASUS profili: Marqo CUDA FP16, CPU text-conditioned outfit puanlayıcı,
Qwen3.5-0.8B GGUF Q4_K_M, CUDA llama-cpp-python 0.3.38. Model/cihaz sürümleri
sabitlenir ve dosyalar SHA256 ile denetlenir. Düşük VRAM veya CUDA yokluğu gizlice
CPU'ya düşürülmez. Sunucu modelleri bir kez açar ve ısıtır; tek worker kullanır.

Git modeli, yerel yolları veya anahtarları dağıtmaz. Gerçek servisten önce:

1. `../clothing_pipeline/README.md` uyarınca görüntü ortamını ve model dosyalarını hazırlayın.
2. Yerel `configs/outfit_demo.local.json` oluşturun (`configs/runtime.example.json`
   alanları örnekler). Native outfit/CLIP/metin encoder dosyaları ve lisanslı
   checkpoint'ler ayrıca edinilmelidir; bu repodaki çekirdek kurulumu bunları indirmez.
3. `make narrator-prepare` sabitlenmiş HF kaynağını ayrı bir ortamda hazırlar.
4. `make chat-prepare` yerel servis ayarı ve 0600 anahtar oluşturur. Var olan yerel
   ayarları sıfırlamaz. İlk oluşturulan profil HF tabanlıdır.
5. `make advanced-prepare` yerel GGUF F16/Q4 dönüşümünü ve CUDA binding'ini hazırlar.
   Bu hazırlayıcı mevcut ASUS/CUDA SM89 ortamına yöneliktir; derleyici/CUDA araçları
   gerekir. Etkin profil değiştirilmez. Dönüşüm için orijinal HF ortamı kullanılır.
   ONNX/TensorRT bağımlılıkları varsayılan Q4 hazırlığı için gerekmez. İsteğe bağlı
   eski hızlandırıcı deneyleri için `make advanced-prepare ADVANCED_FLAGS=--with-accelerators`
   mevcut doğrulanmış ONNX/TensorRT ortamlarının overlay'ini ayrıca hazırlar.
6. Q4 için `configs/narrator_llama_q4_k_m.local.json` profilini gözden geçirip yerel
   `chat_service.local.json` içindeki `narrator_config` alanına gösterin. Kabul edilen
   ASUS kurulumu zaten Q4 profilini kullanır; anahtarı değiştirmeyin.

```sh
make chat-api
```

Varsayılan adres `http://127.0.0.1:8002`; sağlık ve HTTP alanlarının ayrıntıları
[HTTP_KULLANIM.txt](HTTP_KULLANIM.txt) içindedir. `GET /health/ready` servis anahtarıyla
modellerin hazır olduğunu gösterir. Anahtar ayrı güvenli kanaldan paylaşılır.

Örnek yanıtın başlık/açıklama bölümü (tam API gövdesi değildir):

```json
{
  "conversationTitle": "Şık Toplantı Kombini",
  "conversationTitleSource": "model",
  "explanation": "Seçilen kıyafetlere dayanan kısa Türkçe paragraf.",
  "tips": []
}
```

## Yerel dosyalar ve ölçümlerin kapsamı

`.runtime/`, `.venv*/`, `experiments/`, `outputs/`, kişisel görseller, notebook'lar,
GGUF/ağırlık/ONNX/TensorRT dosyaları, önbellekler ve `configs/*.local*` Git dışındadır.
Bu dosyalar bilgisayarda tutulur. Örnek gardrop ve eski deney raporları da Git dışıdır;
`demo-*`, benchmark ve birlikte çalışma betikleri bu yerel fixture'lar olmadan
kendiliğinden çalışmaz. Çekirdek testleri bunlara ihtiyaç duymaz.

Başlık eklenmeden önceki sabit iki senaryoda Q4 doğal anlatım için yerel HTTP
ortalaması yaklaşık 1 saniye; görüntü servisiyle birlikte örneklenen GPU belleği
4047 MiB idi. Bütün isteklerin 1 saniye altında kaldığı iddia edilmez. Yeni başlık
alanının GPU süresine etkisi yeniden ölçülmelidir; CPU testi GPU ölçümü değildir.
Telefon, Spring, PostgreSQL, hotspot ve eşzamanlı çıkarım yük testi bu sonuçlara dahil değildir.

`KULLANIM.txt` ve diğer tarihsel deney notları önceki aşamaları anlatır; güncel
servis profili ve kapsam için bu README ile HTTP belgesini esas alın.
