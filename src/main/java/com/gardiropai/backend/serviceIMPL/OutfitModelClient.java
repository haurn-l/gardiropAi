package com.gardiropai.backend.serviceIMPL;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.gardiropai.backend.dto.request.ChatRequests.Action;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.server.ResponseStatusException;

import java.net.http.HttpClient;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;

@Component
public class OutfitModelClient {
    private final RestClient client;
    private final boolean configured;

    public OutfitModelClient(@Value("${gardirop.chat.base-url}") String url,
                             @Value("${gardirop.chat.api-key}") String key) {
        this.configured = !key.isBlank();
        var requests = new JdkClientHttpRequestFactory(
                HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build());
        requests.setReadTimeout(Duration.ofSeconds(45));
        client = RestClient.builder().baseUrl(url)
                .defaultHeaders(headers -> headers.setBearerAuth(key))
                .requestFactory(requests).build();
    }

    Response turn(UUID key, String body) {
        if (!configured) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "Sohbet modeli yapılandırılmadı.");
        }
        try {
            Response response = client.post().uri("/v1/chat").contentType(MediaType.APPLICATION_JSON)
                    .header("Idempotency-Key", key.toString()).body(body).retrieve().body(Response.class);
            if (response == null) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Sohbet modelinden boş yanıt geldi.");
            }
            return response;
        } catch (RestClientResponseException exception) {
            throw switch (exception.getStatusCode().value()) {
                case 404 -> new ResponseStatusException(HttpStatus.GONE,
                        "Model oturumu sona erdi. Bu sohbet içinde yeni bir öneri başlat.");
                case 409 -> new ResponseStatusException(HttpStatus.CONFLICT,
                        "Modeldeki kombin veya gardırop bağlamı değişti. Sohbeti yenile.");
                case 429, 503 -> new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                        "Model meşgul. Aynı isteği tekrar dene.");
                default -> new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Sohbet modeli isteği tamamlayamadı.");
            };
        } catch (ResourceAccessException exception) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "Sohbet modeline şu anda ulaşılamıyor.");
        } catch (RestClientException exception) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Sohbet modeli yanıtı okunamadı.");
        }
    }

    record Request(String userId, String sessionId, Integer expectedRevision, String message, Action action,
                   String targetItemId, Weather weather, String wardrobeRevision, List<Item> clothes) {}

    record Weather(double temperatureC, String condition, String observedAt) {}

    record Item(String itemId, String category, String subCategory, String title, List<String> colors,
                String accessoryType, Map<String, String> attributes, double[] embedding, String embeddingRevision,
                String embeddingRepresentation, Map<String, Image> images) {}

    record Image(String url) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    record Response(String sessionId, Integer revision, Status status, Outfit outfit, String explanation,
                    String conversationTitle, String conversationTitleSource, String narrationStatus,
                    String question, List<String> lockedItemIds, String wardrobeRevision) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    record Outfit(List<SelectedItem> items) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    record SelectedItem(String itemId, String category) {}

    enum Status { OUTFIT, NO_FEASIBLE_OUTFIT, NEEDS_CLARIFICATION, SEARCH_LIMIT_REACHED }
}
