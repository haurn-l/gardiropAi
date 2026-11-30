package com.gardiropai.backend.serviceIMPL;

import com.gardiropai.backend.dto.request.ChatRequests.Action;
import com.gardiropai.backend.dto.request.ChatRequests.Turn;
import com.gardiropai.backend.dto.response.ChatResponses;
import com.gardiropai.backend.entity.ChatDraftItem;
import com.gardiropai.backend.entity.ChatModelTurn;
import com.gardiropai.backend.entity.ChatSession;
import com.gardiropai.backend.enums.SenderType;
import com.gardiropai.backend.repository.ChatModelTurnRepository;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.Item;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.Request;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.Response;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.SelectedItem;
import com.gardiropai.backend.serviceIMPL.OutfitModelClient.Status;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;

@Service
public class OutfitChatService {
    private final OutfitModelClient model;
    private final OutfitModelWardrobe wardrobe;
    private final IstanbulWeather weather;
    private final ChatService chats;
    private final ChatModelTurnRepository turns;
    private final JsonMapper json;
    private final TransactionTemplate transaction;

    public OutfitChatService(OutfitModelClient model, OutfitModelWardrobe wardrobe, IstanbulWeather weather, ChatService chats,
                             ChatModelTurnRepository turns, JsonMapper json, PlatformTransactionManager transactions) {
        this.model = model;
        this.wardrobe = wardrobe;
        this.weather = weather;
        this.chats = chats;
        this.turns = turns;
        this.json = json;
        this.transaction = new TransactionTemplate(transactions);
    }

    public ChatResponses.Turn turn(Long id, Turn input) {
        // Commit the exact upstream request before calling the model so a timeout can replay it.
        transaction.executeWithoutResult(status -> prepare(id, input));
        return transaction.execute(status -> execute(id, input));
    }

    private void prepare(Long id, Turn input) {
        ChatSession session = chats.lockSession(id);
        String inputBody = json.writeValueAsString(input);
        ChatModelTurn existing = turns.findById(input.requestId()).orElse(null);
        if (existing != null) {
            if (!existing.getChatId().equals(id) || !existing.getInput().equals(inputBody)) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "Aynı istek kimliği farklı bir işlemde kullanıldı.");
            }
            return;
        }
        checkVersion(session, input);
        String content = input.content() == null ? "" : input.content().strip();
        Action action = input.action();
        if (action == null) {
            action = session.getModelSessionId() == null ? Action.CREATE_OUTFIT : Action.UPDATE_GOAL;
        }
        validateAction(session, input, action, content);
        ChatResponses.Weather observed = weather.current();
        List<Item> candidates = wardrobe.candidates(session.getUser().getId(), observed.temperatureC());
        boolean startsSession = action == Action.CREATE_OUTFIT;
        Request request = new Request(session.getUser().getId().toString(),
                startsSession ? null : session.getModelSessionId(), startsSession ? null : session.getModelRevision(),
                content, action, input.targetItemId() == null ? null : input.targetItemId().toString(),
                new OutfitModelClient.Weather(observed.temperatureC(), observed.condition(), observed.observedAt()),
                fingerprint(candidates), candidates);
        turns.save(new ChatModelTurn(input.requestId(), session, inputBody, json.writeValueAsString(request),
                json.writeValueAsString(observed)));
    }

    private ChatResponses.Turn execute(Long id, Turn input) {
        ChatSession session = chats.lockSession(id);
        ChatModelTurn turn = turns.findById(input.requestId()).orElseThrow();
        if (turn.getStatus() == null) {
            checkVersion(session, input);
            if (!Objects.equals(session.getModelSessionId(), turn.getPreviousModelSessionId())
                    || !Objects.equals(session.getModelRevision(), turn.getPreviousModelRevision())) {
                throw conflict();
            }
            Request request = json.readValue(turn.getModelRequest(), Request.class);
            Response response = model.turn(turn.getId(), turn.getModelRequest());
            apply(session, request, response);
            turn.complete(response.status().name(), response.narrationStatus());
        }
        ChatResponses.Weather observed = json.readValue(turn.getWeather(), ChatResponses.Weather.class);
        return new ChatResponses.Turn(turn.getStatus(), turn.getNarrationStatus(), observed, chats.get(id));
    }

    private void apply(ChatSession session, Request request, Response response) {
        if (response.sessionId() == null || response.sessionId().isBlank() || response.revision() == null
                || response.revision() < 0 || response.status() == null
                || !request.wardrobeRevision().equals(response.wardrobeRevision())
                || (request.sessionId() != null && (!request.sessionId().equals(response.sessionId())
                    || response.revision() < request.expectedRevision()))) {
            throw invalidResponse();
        }
        if (response.status() == Status.OUTFIT) chats.updateDraft(session, selectedDraft(request, response));
        if (!request.message().isBlank()) chats.appendMessage(session, SenderType.USER, request.message());
        chats.appendMessage(session, SenderType.AI, assistantMessage(response));
        session.setModelSessionId(response.sessionId());
        session.setModelRevision(response.revision());
        boolean canSetTitle = "Yeni sohbet".equals(session.getTitle())
                || ("fallback".equals(session.getModelTitleSource()) && "model".equals(response.conversationTitleSource()));
        if (canSetTitle && response.conversationTitle() != null
                && response.conversationTitle().length() >= 3 && response.conversationTitle().length() <= 80) {
            session.setTitle(response.conversationTitle());
            session.setModelTitleSource(response.conversationTitleSource());
        }
    }

    private static List<ChatDraftItem> selectedDraft(Request request, Response response) {
        if (response.outfit() == null || response.outfit().items() == null || response.outfit().items().isEmpty()
                || response.lockedItemIds() == null) {
            throw invalidResponse();
        }
        Map<String, Item> candidates = request.clothes().stream().collect(Collectors.toMap(Item::itemId, Function.identity()));
        Set<String> selected = new HashSet<>();
        Set<String> locked = new HashSet<>(response.lockedItemIds());
        for (SelectedItem item : response.outfit().items()) {
            Item candidate = candidates.get(item.itemId());
            if (candidate == null || !candidate.category().equals(item.category()) || !selected.add(item.itemId())) {
                throw invalidResponse();
            }
        }
        if (!selected.containsAll(locked)) throw invalidResponse();
        return response.outfit().items().stream()
                .map(item -> new ChatDraftItem(Long.valueOf(item.itemId()), locked.contains(item.itemId())))
                .toList();
    }

    private static void validateAction(ChatSession session, Turn input, Action action, String content) {
        boolean needsTarget = action == Action.REPLACE_ITEM || action == Action.LOCK_ITEM || action == Action.UNLOCK_ITEM;
        if (needsTarget != (input.targetItemId() != null)
                || ((action == Action.CREATE_OUTFIT || action == Action.UPDATE_GOAL) && content.isBlank())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Bu işlem için gerekli mesaj veya parça kimliği eksik.");
        }
        if (action != Action.CREATE_OUTFIT && session.getModelSessionId() == null) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Önce bir model önerisi oluştur.");
        }
    }

    private static String assistantMessage(Response response) {
        if (response.explanation() != null && !response.explanation().isBlank()) return response.explanation();
        return switch (response.status()) {
            case OUTFIT -> "Gardırobundan bir kombin hazırladım.";
            case NEEDS_CLARIFICATION -> response.question() == null ? "Nasıl bir kombin istiyorsun?" : response.question();
            case NO_FEASIBLE_OUTFIT -> "Bu istek için uygun bir kombin bulunamadı.";
            case SEARCH_LIMIT_REACHED -> "Kombin araması tamamlanamadı. İsteğini sadeleştirip tekrar dene.";
        };
    }

    private static void checkVersion(ChatSession session, Turn input) {
        if (session.getDraftVersion() != input.version()) throw conflict();
    }

    private String fingerprint(List<Item> candidates) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(json.writeValueAsString(candidates).getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private static ResponseStatusException conflict() {
        return new ResponseStatusException(HttpStatus.CONFLICT, "Sohbet değişti. Güncel sohbeti yeniden yükle.");
    }

    private static ResponseStatusException invalidResponse() {
        return new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Modelin döndürdüğü kombin doğrulanamadı.");
    }
}
