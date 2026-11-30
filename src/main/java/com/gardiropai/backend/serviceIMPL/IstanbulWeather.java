package com.gardiropai.backend.serviceIMPL;

import com.gardiropai.backend.dto.response.ChatResponses.Weather;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;

import java.net.http.HttpClient;
import java.time.Clock;
import java.time.DateTimeException;
import java.time.Duration;
import java.time.Instant;

@Component
public class IstanbulWeather {
    private static final Duration LIVE_TTL = Duration.ofMinutes(15);
    private static final Duration FALLBACK_TTL = Duration.ofSeconds(30);
    private static final Weather DEMO = new Weather("İstanbul", 20, "Parçalı bulutlu", "DEMO", null);
    private final RestClient client;
    private final String apiKey;
    private final Clock clock;
    private Weather cached;
    private Instant expires = Instant.MIN;

    @Autowired
    public IstanbulWeather(@Value("${gardirop.weather.base-url}") String url,
                            @Value("${gardirop.weather.api-key}") String apiKey) {
        this(url, apiKey, Clock.systemUTC());
    }

    IstanbulWeather(String url, String apiKey, Clock clock) {
        this.apiKey = apiKey;
        this.clock = clock;
        var requests = new JdkClientHttpRequestFactory(
                HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build());
        requests.setReadTimeout(Duration.ofSeconds(3));
        client = RestClient.builder().baseUrl(url).requestFactory(requests).build();
    }

    synchronized Weather current() {
        if (apiKey.isBlank()) return DEMO;
        if (clock.instant().isBefore(expires)) return cached;
        Weather live = fetch();
        cached = live == null ? DEMO : live;
        expires = clock.instant().plus(live == null ? FALLBACK_TTL : LIVE_TTL);
        return cached;
    }

    private Weather fetch() {
        try {
            JsonNode body = client.get().uri(builder -> builder.path("/data/2.5/weather")
                            .queryParam("lat", "41.0082").queryParam("lon", "28.9784")
                            .queryParam("units", "metric").queryParam("lang", "tr").queryParam("appid", "{key}")
                            .build(apiKey))
                    .retrieve().body(JsonNode.class);
            if (body == null || !body.at("/main/temp").isNumber() || !body.at("/weather/0/description").isString()) {
                return null;
            }
            double temperature = body.at("/main/temp").asDouble();
            String description = body.at("/weather/0/description").asString();
            if (!Double.isFinite(temperature) || temperature < -90 || temperature > 65
                    || description.isBlank() || description.length() > 200) return null;
            long timestamp = body.path("dt").asLong(0);
            String observedAt = timestamp > 0 ? Instant.ofEpochSecond(timestamp).toString() : null;
            return new Weather("İstanbul", temperature, description, "LIVE", observedAt);
        } catch (RestClientException | DateTimeException exception) {
            return null;
        }
    }
}
