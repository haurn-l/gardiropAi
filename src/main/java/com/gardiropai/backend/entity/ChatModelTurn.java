package com.gardiropai.backend.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.util.UUID;

@Entity
@Table(name = "chat_model_turns")
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ChatModelTurn {
    @Id
    private UUID id;

    @Column(nullable = false, updatable = false)
    private Long chatId;

    @Column(nullable = false, updatable = false, columnDefinition = "text")
    private String input;

    @Column(columnDefinition = "text")
    private String modelRequest;

    @Column(nullable = false, updatable = false, columnDefinition = "text")
    private String weather;

    private String previousModelSessionId;
    private Integer previousModelRevision;

    private String status;

    private String narrationStatus;

    public ChatModelTurn(UUID id, ChatSession session, String input, String modelRequest, String weather) {
        this.id = id;
        this.chatId = session.getId();
        this.input = input;
        this.modelRequest = modelRequest;
        this.weather = weather;
        this.previousModelSessionId = session.getModelSessionId();
        this.previousModelRevision = session.getModelRevision();
    }

    public void complete(String status, String narrationStatus) {
        this.status = status;
        this.narrationStatus = narrationStatus;
        this.modelRequest = null;
    }
}
