package com.gardiropai.backend.serviceIMPL;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import org.springframework.web.server.ResponseStatusException;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SivasWeatherTests {
    @Test
    void returnsFreeSivasWeatherAndNeverPresentsAnExpiredReadingAsLive() throws Exception {
        Instant observed = Instant.parse("2026-12-01T10:00:00Z");
        var response = """
                {"current_units":{"temperature_2m":"°C"},
                 "current":{"temperature_2m":0.6,"weather_code":3,"time":%d}}
                """.formatted(observed.getEpochSecond()).getBytes(StandardCharsets.UTF_8);
        var clock = new TestClock(observed);
        AtomicInteger calls = new AtomicInteger();
        AtomicReference<String> query = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/forecast", exchange -> {
            try (exchange) {
                query.set(exchange.getRequestURI().getRawQuery());
                boolean available = calls.incrementAndGet() == 1;
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(available ? 200 : 503, available ? response.length : -1);
                if (available) exchange.getResponseBody().write(response);
            }
        });
        server.start();
        try {
            var service = new SivasWeather("http://127.0.0.1:" + server.getAddress().getPort(), clock);
            var current = service.current();
            assertEquals("Sivas", current.city());
            assertEquals("LIVE", current.source());
            assertEquals("Kapalı", current.condition());
            assertEquals(0.6, current.temperatureC());
            assertEquals(observed.toString(), current.observedAt());
            assertTrue(query.get().contains("latitude=39.74833"));
            assertTrue(query.get().contains("longitude=37.01611"));
            assertFalse(query.get().contains("apikey"));

            clock.advance(Duration.ofMinutes(4));
            assertSame(current, service.current());
            assertEquals(1, calls.get());

            clock.advance(Duration.ofMinutes(1));
            assertSame(current, service.current());
            assertEquals(2, calls.get());

            clock.advance(Duration.ofMinutes(26));
            var unavailable = assertThrows(ResponseStatusException.class, service::current);
            assertEquals(503, unavailable.getStatusCode().value());
        } finally {
            server.stop(0);
        }
    }

    private static final class TestClock extends Clock {
        private Instant now;

        private TestClock(Instant now) { this.now = now; }

        @Override public ZoneId getZone() { return ZoneOffset.UTC; }
        @Override public Clock withZone(ZoneId zone) { return Clock.fixed(now, zone); }
        @Override public Instant instant() { return now; }

        private void advance(Duration duration) {
            now = now.plus(duration);
        }
    }
}
