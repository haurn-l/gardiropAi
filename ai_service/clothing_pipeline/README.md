

## Beş ana kategori (wardrobe5-v1)

Kurulum kapsamı, HTTP uçları ve sohbet servisiyle eşleme için
[AI devir notunu](../AI_HANDOFF.md) okuyun.

Görüntü HTTP servisi `UST_GIYIM`, `ALT_GIYIM`, `DIS_GIYIM`, `AYAKKABI` ve
`AKSESUAR` kabul eder. Bu kodlar sohbet servisindeki upper/lower/outer/shoes/accessory
rolleriyle eşleşir. `/v1/clothing/taxonomy` beş ana kategoriyi listeler.

Temizleme ve FRONT/BACK 1536D embedding bütün kategoriler için aynı akışta çalışır.
Mevcut öğrenilmiş parent LR yalnız orijinal 20 üst/alt/dış alt türünü kapsar;
ağırlıklar yeniden eğitilmedi, orijinal classId ve `clothing20-v1` alt tür sürümü korunur.
Ayakkabı ve aksesuar için alt tür sayısı 0, `subtypeInferenceAvailable=false` ve
sonuçta `subCategory=null` döner. Ana kategori istekteki geçerli değerden korunur;
bu iki kategoriye giyim alt türü veya sahte güven puanı atanmaz. Ana kategori
sürümü ayrı `mainCategoryVersion=wardrobe5-v1` alanında belirtilir.
