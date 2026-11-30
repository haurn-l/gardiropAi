package com.gardiropai.backend.serviceIMPL;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.assertj.core.api.Assertions.assertThat;

class IstanbulWeatherTests {
    @Test
    void usesMetricWeatherForFifteenMinutesAndFallsBackAfterAnUpstreamError() throws Exception {
        AtomicInteger calls = new AtomicInteger();
        AtomicReference<String> query = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/data/2.5/weather", exchange -> {
            try (exchange) {
                query.set(exchange.getRequestURI().getRawQuery());
                boolean success = calls.incrementAndGet() == 1;
                byte[] body = """
                        {"main":{"temp":8.3},"weather":[{"description":"yağmurlu"}],"dt":1796043600}
                        """.getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(success ? 200 : 503, success ? body.length : -1);
                if (success) exchange.getResponseBody().write(body);
            }
        });
        server.start();
        try {
            TestClock clock = new TestClock();
            IstanbulWeather weather = new IstanbulWeather("http://127.0.0.1:" + server.getAddress().getPort(), "test-key", clock);
            var live = weather.current();
            assertThat(live.source()).isEqualTo("LIVE");
            assertThat(live.temperatureC()).isEqualTo(8.3);
            assertThat(live.condition()).isEqualTo("yağmurlu");
            assertThat(live.observedAt()).isEqualTo(Instant.ofEpochSecond(1796043600).toString());
            assertThat(query.get()).contains("units=metric", "lang=tr", "appid=test-key");
            clock.advance(Duration.ofMinutes(14));
            assertThat(weather.current()).isEqualTo(live);
            assertThat(calls.get()).isEqualTo(1);
            clock.advance(Duration.ofMinutes(1));
            assertThat(weather.current().source()).isEqualTo("DEMO");
            assertThat(weather.current().temperatureC()).isEqualTo(20);
            assertThat(calls.get()).isEqualTo(2);
        } finally {
            server.stop(0);
        }
    }

    private static final class TestClock extends Clock {
        private Instant now = Instant.parse("2026-12-01T10:00:00Z");

        @Override public ZoneId getZone() { return ZoneOffset.UTC; }
        @Override public Clock withZone(ZoneId zone) { return Clock.fixed(now, zone); }
        @Override public Instant instant() { return now; }

        private void advance(Duration duration) {
            now = now.plus(duration);
        }
    }
}
