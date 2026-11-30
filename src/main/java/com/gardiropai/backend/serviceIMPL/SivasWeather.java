package com.gardiropai.backend.serviceIMPL;

import com.gardiropai.backend.dto.response.ChatResponses.Weather;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Primary;
import org.springframework.http.HttpStatus;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;

import java.net.http.HttpClient;
import java.time.Clock;
import java.time.DateTimeException;
import java.time.Duration;
import java.time.Instant;

@Component
@Primary
@ConditionalOnProperty(prefix = "gardirop.weather.sivas", name = "enabled", havingValue = "true")
public final class SivasWeather extends IstanbulWeather {
    private static final String LATITUDE = "39.74833";
    private static final String LONGITUDE = "37.01611";
    private static final Duration REFRESH_AFTER = Duration.ofMinutes(5);
    private static final Duration MAX_READING_AGE = Duration.ofMinutes(30);

    private final RestClient forecast;
    private final Clock clock;
    private Weather cachedReading;
    private Instant cachedTimestamp;
    private Instant refreshAt = Instant.MIN;

    @Autowired
    public SivasWeather(@Value("${gardirop.weather.sivas.base-url:https://api.open-meteo.com}") String url) {
        this(url, Clock.systemUTC());
    }

    SivasWeather(String url, Clock clock) {
        super(url, "", clock);
        this.clock = clock;
        var http = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1)
                .connectTimeout(Duration.ofSeconds(3)).build();
        var requests = new JdkClientHttpRequestFactory(http);
        requests.setReadTimeout(Duration.ofSeconds(4));
        forecast = RestClient.builder().baseUrl(url).requestFactory(requests).build();
    }

    @Override
    synchronized Weather current() {
        Instant now = clock.instant();
        if (cachedReading != null && now.isBefore(refreshAt)) return cachedReading;

        try {
            return fetch(now);
        } catch (RestClientException | DateTimeException | IllegalArgumentException exception) {
            if (cachedReading != null && !cachedTimestamp.isBefore(now.minus(MAX_READING_AGE))) {
                return cachedReading;
            }
            throw new ResponseStatusException(
                    HttpStatus.SERVICE_UNAVAILABLE, "Sivas hava durumu şu anda alınamadı.", exception);
        }
    }

    private Weather fetch(Instant now) {
        JsonNode body = forecast.get().uri(uri -> uri.path("/v1/forecast")
                        .queryParam("latitude", LATITUDE)
                        .queryParam("longitude", LONGITUDE)
                        .queryParam("current", "temperature_2m,weather_code")
                        .queryParam("temperature_unit", "celsius")
                        .queryParam("timezone", "GMT")
                        .queryParam("timeformat", "unixtime")
                        .build())
                .retrieve().body(JsonNode.class);
        if (body == null || !body.at("/current/temperature_2m").isNumber()
                || !body.at("/current/time").isIntegralNumber()
                || !body.at("/current/weather_code").isIntegralNumber()
                || !"°C".equals(body.at("/current_units/temperature_2m").asString())) {
            throw new IllegalArgumentException("Missing Open-Meteo current-weather fields");
        }

        double temperature = body.at("/current/temperature_2m").asDouble();
        Instant timestamp = Instant.ofEpochSecond(body.at("/current/time").asLong());
        if (!Double.isFinite(temperature) || temperature < -90 || temperature > 65
                || timestamp.isBefore(now.minus(MAX_READING_AGE))
                || timestamp.isAfter(now.plus(Duration.ofMinutes(15)))) {
            throw new IllegalArgumentException("Invalid or expired Open-Meteo reading");
        }

        String condition = condition(body.at("/current/weather_code").asInt());
        cachedReading = new Weather("Sivas", temperature, condition, "LIVE", timestamp.toString());
        cachedTimestamp = timestamp;
        Instant nextRefresh = now.plus(REFRESH_AFTER);
        Instant expiry = timestamp.plus(MAX_READING_AGE);
        refreshAt = nextRefresh.isBefore(expiry) ? nextRefresh : expiry;
        return cachedReading;
    }

    private static String condition(int code) {
        return switch (code) {
            case 0 -> "Açık";
            case 1 -> "Az bulutlu";
            case 2 -> "Parçalı bulutlu";
            case 3 -> "Kapalı";
            case 45, 48 -> "Sisli";
            case 51, 53, 55 -> "Çiseleme";
            case 56, 57 -> "Donan çiseleme";
            case 61, 63, 65 -> "Yağmur";
            case 66, 67 -> "Donan yağmur";
            case 71, 73, 75, 77 -> "Kar";
            case 80, 81, 82 -> "Sağanak";
            case 85, 86 -> "Kar sağanağı";
            case 95, 96, 99 -> "Gök gürültülü sağanak";
            default -> throw new IllegalArgumentException("Unknown WMO weather code");
        };
    }
}
