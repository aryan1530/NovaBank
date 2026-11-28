package com.novabank.txn.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.novabank.txn.repo.OutboxEventRepository;
import com.novabank.txn.repo.TransferRepository;
import com.sun.net.httpserver.HttpServer;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.io.IOException;
import java.math.BigDecimal;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers(disabledWithoutDocker = true)
class TransferFlowIntegrationTest {
    @Container
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("postgres:16-alpine");
    private static HttpServer mockServices;
    private static int mockPort;
    private static final AtomicInteger balanceCalls = new AtomicInteger();
    private static final AtomicInteger ledgerCalls = new AtomicInteger();
    private static final AtomicInteger fraudCalls = new AtomicInteger();

    @DynamicPropertySource
    static void database(DynamicPropertyRegistry properties) {
        properties.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        properties.add("spring.datasource.username", POSTGRES::getUsername);
        properties.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @Autowired TransferRepository transfers;
    @Autowired OutboxEventRepository outbox;
    private TransferService service;

    @BeforeAll
    static void startMockDownstreamServices() throws IOException {
        mockServices = HttpServer.create(new InetSocketAddress("localhost", 0), 0);
        mockPort = mockServices.getAddress().getPort();
        mockServices.createContext("/internal/accounts/apply-transfer", exchange -> respond(exchange, balanceCalls, "{}"));
        mockServices.createContext("/internal/ledger/entries", exchange -> respond(exchange, ledgerCalls, "{}"));
        mockServices.createContext("/internal/score", exchange -> respond(exchange, fraudCalls,
                "{\"score\":0.10,\"threshold\":0.85,\"reasons\":[\"model:amount\"]}"));
        mockServices.start();
    }

    @AfterAll
    static void stopMockDownstreamServices() {
        if (mockServices != null) mockServices.stop(0);
    }

    @BeforeEach
    void createTransferService() {
        balanceCalls.set(0);
        ledgerCalls.set(0);
        fraudCalls.set(0);
        String base = "http://localhost:" + mockPort;
        service = new TransferService(transfers, null, outbox, new ObjectMapper(), null,
                base, base, base, "integration-test-token", new BigDecimal("0.85"),
                new BigDecimal("100000"), new SimpleMeterRegistry());
    }

    @Test
    void persistsTransferAndOutboxAndReplaysIdempotentResultWithoutRepeatingSideEffects() {
        var request = new TransferService.TransferRequest(71L, 72L, new BigDecimal("12.34"), "UPI", "integration");
        var first = service.transfer(71L, "integration-key-1", request);
        var replay = service.transfer(71L, "integration-key-1", request);

        assertEquals("COMPLETED", first.status());
        assertEquals(first.id(), replay.id());
        assertEquals(1, transfers.count());
        assertEquals(2, outbox.count());
        assertEquals(1, balanceCalls.get());
        assertEquals(1, ledgerCalls.get());
        assertEquals(1, fraudCalls.get());
    }

    @Test
    void refusesIdempotencyKeyReuseForDifferentTransferPayload() {
        var first = new TransferService.TransferRequest(71L, 72L, new BigDecimal("12.34"), "UPI", "integration");
        var changed = new TransferService.TransferRequest(71L, 73L, new BigDecimal("12.34"), "UPI", "integration");
        service.transfer(71L, "integration-key-2", first);
        assertThrows(RuntimeException.class, () -> service.transfer(71L, "integration-key-2", changed));
        assertEquals(1, transfers.count());
        assertEquals(1, balanceCalls.get());
    }

    private static void respond(com.sun.net.httpserver.HttpExchange exchange, AtomicInteger count, String body) throws IOException {
        count.incrementAndGet();
        exchange.getRequestBody().readAllBytes();
        byte[] response = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", "application/json");
        exchange.sendResponseHeaders(200, response.length);
        try (var output = exchange.getResponseBody()) { output.write(response); }
    }
}
