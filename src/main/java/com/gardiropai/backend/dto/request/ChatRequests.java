package com.gardiropai.backend.dto.request;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.constraints.Size;

import java.util.List;
import java.util.UUID;

public final class ChatRequests {
    private ChatRequests() {
    }

    public record Start(@Size(max = 255) String title) {
    }

    public record SendMessage(@NotBlank String content) {
    }

    public record DraftItem(@NotNull @Positive Long clothingItemId, @NotNull Boolean locked) {
    }

    public record ReplaceDraft(@NotNull @PositiveOrZero Long version,
                               @NotNull List<@NotNull @Valid DraftItem> items) {
    }

    public record ConfirmDraft(@NotNull @PositiveOrZero Long version) {
    }

    public record Turn(@NotNull UUID requestId, @NotNull @PositiveOrZero Long version,
                       @Size(max = 8000) String content, Action action, @Positive Long targetItemId) {
    }

    public enum Action {
        CREATE_OUTFIT, UPDATE_GOAL, REPLACE_ITEM, LOCK_ITEM, UNLOCK_ITEM, EXPLAIN_OUTFIT
    }
}
