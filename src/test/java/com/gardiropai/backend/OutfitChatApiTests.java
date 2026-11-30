package com.gardiropai.backend;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class OutfitChatApiTests {
    private static final String CHATS = "/api/v1/chats";
    private static final String ENCODER = "c56244cc94f92419e8369fa71efdaf403b124ce8";
    private static final ModelFixture MODEL = new ModelFixture();

    @Autowired private MockMvc mvc;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private JsonMapper json;

    @DynamicPropertySource
    static void configure(DynamicPropertyRegistry props) {
        props.add("gardirop.chat.base-url", MODEL::url);
        props.add("gardirop.chat.api-key", () -> "chat-fixture");
    }

    @BeforeEach
    void reset() {
        MODEL.calls.clear();
        MODEL.selected = List.of();
        MODEL.unavailable = false;
        MODEL.noOutfit = false;
    }

    @AfterAll
    static void stop() {
        MODEL.server.stop(0);
    }

    @Test
    void createsAndLocksASuggestionWithOnlyCleanModelReadyItems() throws Exception {
        long chatId = startChat();
        long owner = jdbc.queryForObject("select user_id from chat_sessions where id=?", Long.class, chatId);
        long top = addReady("UST_GIYIM", "TEMIZ", owner, "Gömlek");
        long bottom = addReady("ALT_GIYIM", "TEMIZ", owner, "Etek");
        long shoes = addReady("AYAKKABI", "TEMIZ", owner, null);
        long belt = addReady("AKSESUAR", "TEMIZ", owner, "Kemer");
        long dirty = addReady("UST_GIYIM", "KIRLI", owner, "Kazak");
        long old = addClothing(owner, "UST_GIYIM", "TEMIZ", "Eski");
        MODEL.selected = List.of(top, bottom, shoes);
        UUID gesture = UUID.randomUUID();
        Map<String, Object> create = Map.of("requestId", gesture, "version", 0, "content", "Bugün ne giyeyim?");
        turn(chatId, create).andExpect(status().isOk())
                .andExpect(jsonPath("$.weather.source").value("DEMO"))
                .andExpect(jsonPath("$.status").value("OUTFIT"))
                .andExpect(jsonPath("$.chat.title").value("Günlük Kombin Önerisi"))
                .andExpect(jsonPath("$.chat.titleSource").value("model"))
                .andExpect(jsonPath("$.chat.messages.length()").value(2))
                .andExpect(jsonPath("$.chat.messages[1].senderRole").value("AI"))
                .andExpect(jsonPath("$.chat.draft.version").value(1))
                .andExpect(jsonPath("$.chat.draft.items[2].clothingItemId").value(shoes));

        turn(chatId, create).andExpect(status().isOk()).andExpect(jsonPath("$.chat.messages.length()").value(2));
        assertThat(MODEL.calls).hasSize(1);
        Call createCall = MODEL.calls.getFirst();
        JsonNode request = json.readTree(createCall.body());
        assertThat(createCall.authorization()).isEqualTo("Bearer chat-fixture");
        assertThat(createCall.key()).isEqualTo(gesture.toString());
        assertThat(request.path("sessionId").isNull()).isTrue();
        assertThat(request.at("/weather/temperatureC").asDouble()).isEqualTo(20);
        assertThat(request.at("/weather/source").isMissingNode()).isTrue();
        List<String> ids = request.path("clothes").values().stream().map(node -> node.path("itemId").asString()).toList();
        assertThat(ids).contains(Long.toString(top), Long.toString(bottom), Long.toString(shoes), Long.toString(belt))
                .doesNotContain(Long.toString(dirty), Long.toString(old));
        JsonNode shoe = request.path("clothes").values().stream()
                .filter(row -> row.path("itemId").asString().equals(Long.toString(shoes))).findFirst().orElseThrow();
        assertThat(shoe.path("category").asString()).isEqualTo("shoes");
        assertThat(shoe.path("embedding").size()).isEqualTo(1536);
        assertThat(shoe.at("/images/FRONT/url").asString()).startsWith("http://127.0.0.1:8080/api/clothes/vision-drafts/");
        JsonNode beltItem = request.path("clothes").values().stream()
                .filter(row -> row.path("itemId").asString().equals(Long.toString(belt))).findFirst().orElseThrow();
        assertThat(beltItem.path("accessoryType").asString()).isEqualTo("belt");

        turn(chatId, Map.of("requestId", UUID.randomUUID(), "version", 1, "action", "LOCK_ITEM", "targetItemId", top))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.chat.draft.items[0].locked").value(true))
                .andExpect(jsonPath("$.chat.draft.version").value(2));
        JsonNode lockRequest = json.readTree(MODEL.calls.get(1).body());
        assertThat(lockRequest.path("sessionId").asString()).isEqualTo("model-fixture-session");
        assertThat(lockRequest.path("expectedRevision").asInt()).isEqualTo(5);

        mvc.perform(post(CHATS + "/{id}/draft/confirm", chatId)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"version\":2}"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.combineId").isNumber());
    }

    @Test
    void retriesTheSameBodyAfterAnUpstreamFailure() throws Exception {
        long chatId = startChat();
        Map<String, Object> input = Map.of("requestId", UUID.randomUUID(), "version", 0, "content", "Bana kombin öner");
        MODEL.unavailable = true;
        turn(chatId, input).andExpect(status().isServiceUnavailable());
        mvc.perform(get(CHATS + "/{id}", chatId)).andExpect(jsonPath("$.messages.length()").value(0));

        MODEL.unavailable = false;
        MODEL.noOutfit = true;
        turn(chatId, input).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("NO_FEASIBLE_OUTFIT"))
                .andExpect(jsonPath("$.chat.draft.items.length()").value(0))
                .andExpect(jsonPath("$.chat.messages.length()").value(2));
        assertThat(MODEL.calls).hasSize(2);
        assertThat(MODEL.calls.getFirst()).isEqualTo(MODEL.calls.getLast());
    }

    @Test
    void refusesAnOutfitForAnItemThatWasNotSent() throws Exception {
        long chatId = startChat();
        MODEL.selected = List.of(-1L);
        turn(chatId, Map.of("requestId", UUID.randomUUID(), "version", 0, "content", "Kombin seç"))
                .andExpect(status().isBadGateway());
        mvc.perform(get(CHATS + "/{id}", chatId)).andExpect(jsonPath("$.messages.length()").value(0));
    }

    private long startChat() throws Exception {
        String body = mvc.perform(post(CHATS + "/start").contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isCreated()).andReturn().getResponse().getContentAsString();
        return json.readTree(body).required("id").asLong();
    }

    private ResultActions turn(long chatId, Map<String, Object> input) throws Exception {
        return mvc.perform(post(CHATS + "/{id}/turns", chatId).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(input)));
    }

    private long addClothing(long owner, String category, String state, String subtype) {
        return jdbc.queryForObject("""
                insert into clothes (user_id, category, season, status, sub_category)
                values (?, ?, 'HER_MEVSIM', ?, ?) returning id
                """, Long.class, owner, category, state, subtype);
    }

    private long addReady(String category, String state, long owner, String subtype) {
        long item = addClothing(owner, category, state, subtype);
        UUID draft = UUID.randomUUID();
        String image = "/api/clothes/vision-drafts/" + draft + "/images/";
        jdbc.update("update clothes set image_url=?, back_image_url=? where id=?",
                image + "FRONT?revision=3", image + "BACK?revision=3", item);
        double[] values = new double[1536];
        values[0] = values[768] = 1 / Math.sqrt(2);
        String embedding = json.writeValueAsString(Map.of("encoderRevision", ENCODER,
                "fusionMethod", "concat_unit_front_back_div_sqrt2", "viewOrder", List.of("FRONT", "BACK"), "values", values));
        jdbc.update("""
                insert into clothing_vision_drafts (id, model_job_id, saved_revision, clothing_item_id, embedding)
                values (?, ?, 3, ?, cast(? as jsonb))
                """, draft, "test-job-" + draft, item, embedding);
        return item;
    }

    private record Call(String authorization, String key, String body) {}

    private static final class ModelFixture {
        private final HttpServer server;
        private final JsonMapper json = JsonMapper.builder().build();
        private final List<Call> calls = new CopyOnWriteArrayList<>();
        private volatile List<Long> selected = List.of();
        private volatile boolean unavailable;
        private volatile boolean noOutfit;

        private ModelFixture() {
            try {
                server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
                server.createContext("/v1/chat", this::handle);
                server.start();
            } catch (IOException exception) {
                throw new UncheckedIOException(exception);
            }
        }

        private String url() {
            return "http://127.0.0.1:" + server.getAddress().getPort();
        }

        private void handle(HttpExchange exchange) throws IOException {
            try (exchange) {
                String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
                calls.add(new Call(exchange.getRequestHeaders().getFirst("Authorization"),
                        exchange.getRequestHeaders().getFirst("Idempotency-Key"), body));
                if (unavailable) {
                    send(exchange, 503, Map.of("code", "CAPACITY"));
                    return;
                }
                JsonNode request = json.readTree(body);
                boolean locking = "LOCK_ITEM".equals(request.path("action").asString());
                var chosen = selected.stream().map(id -> {
                    String role = request.path("clothes").values().stream()
                            .filter(item -> item.path("itemId").asString().equals(id.toString()))
                            .map(item -> item.path("category").asString()).findFirst().orElse("upper");
                    return Map.of("itemId", id.toString(), "category", role);
                }).toList();
                send(exchange, 200, Map.ofEntries(
                        Map.entry("sessionId", "model-fixture-session"),
                        Map.entry("revision", locking ? 6 : 5),
                        Map.entry("status", noOutfit ? "NO_FEASIBLE_OUTFIT" : "OUTFIT"),
                        Map.entry("outfit", Map.of("items", chosen)),
                        Map.entry("explanation", noOutfit ? "" : "Bu parçalar birbiriyle uyumlu."),
                        Map.entry("conversationTitle", "Günlük Kombin Önerisi"),
                        Map.entry("conversationTitleSource", "model"),
                        Map.entry("lockedItemIds", locking ? List.of(request.path("targetItemId").asString()) : List.of()),
                        Map.entry("wardrobeRevision", request.path("wardrobeRevision").asString()),
                        Map.entry("narrationStatus", noOutfit ? "NOT_RUN" : "GENERATED")));
            }
        }

        private void send(HttpExchange exchange, int status, Map<String, Object> payload) throws IOException {
            byte[] bytes = json.writeValueAsBytes(payload);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
        }
    }
}
