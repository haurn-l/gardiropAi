package com.gardiropai.backend.repository;

import com.gardiropai.backend.entity.ChatModelTurn;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.UUID;

public interface ChatModelTurnRepository extends JpaRepository<ChatModelTurn, UUID> {
}
