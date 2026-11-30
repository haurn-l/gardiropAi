package com.gardiropai.backend.serviceIMPL;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.gardiropai.backend.entity.ClothingItem;
import com.gardiropai.backend.entity.ClothingVisionDraft;
import com.gardiropai.backend.enums.Category;
import com.gardiropai.backend.enums.ItemStatus;
import com.gardiropai.backend.enums.Season;
import com.gardiropai.backend.repository.ClothingItemRepository;
import com.gardiropai.backend.repository.ClothingVisionDraftRepository;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.Image;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.Item;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.net.URI;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.stream.Collectors;

@Component
public class OutfitModelWardrobe {
    private static final String ENCODER_REVISION = "c56244cc94f92419e8369fa71efdaf403b124ce8";
    private static final String FUSION = "concat_unit_front_back_div_sqrt2";
    private static final String VISION_PATH = "/api/clothes/vision-drafts/";
    private static final Locale TURKISH = Locale.forLanguageTag("tr");
    private final ClothingItemRepository clothes;
    private final ClothingVisionDraftRepository photos;
    private final JsonMapper json;
    private final URI imageOrigin;

    public OutfitModelWardrobe(ClothingItemRepository clothes, ClothingVisionDraftRepository photos, JsonMapper json,
                               @Value("${gardirop.chat.image-origin}") URI imageOrigin) {
        this.clothes = clothes;
        this.photos = photos;
        this.json = json;
        this.imageOrigin = imageOrigin;
    }

    List<Item> candidates(Long userId, double temperatureC) {
        List<ClothingItem> items = clothes.findWardrobeItems(userId, ItemStatus.TEMIZ, null, null).stream()
                .filter(item -> item.getCategory() != Category.EKIPMAN && suitable(item, temperatureC))
                .toList();
        if (items.isEmpty()) return List.of();
        Map<Long, ClothingVisionDraft> byItem = photos.findByClothingItemIdIn(items.stream().map(ClothingItem::getId).toList())
                .stream().collect(Collectors.toMap(ClothingVisionDraft::getClothingItemId, draft -> draft));
        return items.stream().map(item -> candidate(item, byItem.get(item.getId())))
                .filter(Objects::nonNull).limit(300).toList();
    }

    private Item candidate(ClothingItem item, ClothingVisionDraft draft) {
        if (draft == null || draft.getEmbedding() == null || !isVisionPath(item.getImageUrl())) return null;
        StoredEmbedding embedding = json.readValue(draft.getEmbedding(), StoredEmbedding.class);
        if (!embedding.compatible()) return null;

        String subtype = shortSubtype(item.getSubCategory());
        Map<String, String> attributes = knownAttributes(item);
        String accessory = accessory(item, subtype, attributes);
        Map<String, Image> images = new LinkedHashMap<>();
        images.put("FRONT", new Image(imageOrigin.resolve(item.getImageUrl()).toString()));
        if (isVisionPath(item.getBackImageUrl())) {
            images.put("BACK", new Image(imageOrigin.resolve(item.getBackImageUrl()).toString()));
        }
        List<String> colors = hasText(item.getColor()) ? List.of(item.getColor()) : List.of();
        String title = hasText(item.getName()) ? item.getName() : "";
        return new Item(item.getId().toString(), role(item.getCategory()), subtype, title, colors, accessory,
                attributes, embedding.values(), embedding.encoderRevision(), "unit_pair1536-v1", images);
    }

    private Map<String, String> knownAttributes(ClothingItem item) {
        Map<String, String> attrs = new LinkedHashMap<>();
        if (item.getCustomTags() == null) return attrs;
        for (JsonNode node : json.readTree(item.getCustomTags()).values()) {
            String tag = node.asString().strip().toLowerCase(Locale.ROOT);
            switch (tag) {
                case "thermal_weight:light", "thermal_weight:medium", "thermal_weight:heavy" ->
                        attrs.put("thermal_weight", tag.substring("thermal_weight:".length()));
                case "headwear_style:flat_cap", "headwear_style:baseball_cap", "headwear_style:other" ->
                        attrs.put("headwear_style", tag.substring("headwear_style:".length()));
                default -> { }
            }
        }
        return attrs;
    }

    private static String accessory(ClothingItem item, String subtype, Map<String, String> attrs) {
        if (item.getCategory() != Category.AKSESUAR) return null;
        String label = subtype == null ? "" : subtype.strip().toLowerCase(TURKISH);
        return switch (label) {
            case "saat", "kol saati" -> "watch";
            case "kemer" -> "belt";
            case "kasket" -> {
                attrs.putIfAbsent("headwear_style", "flat_cap");
                yield "hat";
            }
            case "şapka", "bere" -> "hat";
            default -> "other";
        };
    }

    private static boolean suitable(ClothingItem item, double temperatureC) {
        if (item.getCategory() == Category.AKSESUAR || item.getCategory() == Category.AYAKKABI) return true;
        if (temperatureC <= 10) return item.getSeason() != Season.YAZ;
        return temperatureC < 25 || item.getSeason() != Season.KIS;
    }

    private static boolean isVisionPath(String value) {
        return value != null && value.startsWith(VISION_PATH);
    }

    private static String shortSubtype(String value) {
        if (!hasText(value)) return null;
        return value.substring(0, Math.min(value.length(), 100));
    }

    private static boolean hasText(String value) {
        return value != null && !value.isBlank();
    }

    private static String role(Category category) {
        return switch (category) {
            case UST_GIYIM -> "upper";
            case ALT_GIYIM -> "lower";
            case DIS_GIYIM -> "outer";
            case AYAKKABI -> "shoes";
            case AKSESUAR -> "accessory";
            case EKIPMAN -> throw new IllegalArgumentException("Ekipman does not have an outfit role");
        };
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    record StoredEmbedding(String encoderRevision, String fusionMethod, List<String> viewOrder, double[] values) {
        boolean compatible() {
            return ENCODER_REVISION.equals(encoderRevision) && FUSION.equals(fusionMethod)
                    && List.of("FRONT", "BACK").equals(viewOrder) && values != null && values.length == 1536
                    && Arrays.stream(values).allMatch(Double::isFinite)
                    && unitHalf(0) && unitHalf(768);
        }

        private boolean unitHalf(int from) {
            double squared = 0;
            for (int i = from; i < from + 768; i++) squared += values[i] * values[i];
            return Math.abs(Math.sqrt(squared) - 1 / Math.sqrt(2)) <= .0001;
        }
    }
}
