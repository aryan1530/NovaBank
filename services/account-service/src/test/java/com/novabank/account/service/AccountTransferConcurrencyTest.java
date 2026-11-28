package com.novabank.account.service;

import com.novabank.account.domain.Account;
import com.novabank.account.repo.AccountRepository;
import com.novabank.common.exception.BusinessException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Import(AccountService.class)
@Testcontainers(disabledWithoutDocker = true)
class AccountTransferConcurrencyTest {
    @Container
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("postgres:16-alpine");

    @DynamicPropertySource
    static void database(DynamicPropertyRegistry properties) {
        properties.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        properties.add("spring.datasource.username", POSTGRES::getUsername);
        properties.add("spring.datasource.password", POSTGRES::getPassword);
        properties.add("novabank.customer-service-url", () -> "http://localhost:1");
        properties.add("novabank.internal-token", () -> "integration-test-token");
    }

    @Autowired AccountRepository accounts;
    @Autowired AccountService accountService;

    @Test
    @Transactional(propagation = Propagation.NOT_SUPPORTED)
    void concurrentDebitsNeverMakeBalanceNegative() throws Exception {
        Account debit = accounts.saveAndFlush(account(1001L, "100.00"));
        Account credit = accounts.saveAndFlush(account(1002L, "0.00"));
        var pool = Executors.newFixedThreadPool(20);
        try {
            var tasks = new ArrayList<java.util.concurrent.Future<Boolean>>();
            for (int i = 0; i < 20; i++) {
                long transferId = i + 1L;
                Long debitId = debit.getId();
                Long creditId = credit.getId();
                tasks.add(pool.submit(() -> {
                    try {
                        accountService.applyTransfer(transferId, 1001L, debitId, creditId, new BigDecimal("10.00"));
                        return true;
                    } catch (BusinessException ex) {
                        return false;
                    }
                }));
            }
            int succeeded = 0;
            for (var task : tasks) {
                try {
                    if (task.get()) succeeded++;
                } catch (ExecutionException ex) {
                    throw new AssertionError("Unexpected concurrent transfer error", ex.getCause());
                }
            }
            assertEquals(10, succeeded);
            BigDecimal remaining = accounts.findById(debit.getId()).orElseThrow().getBalance();
            assertTrue(remaining.compareTo(BigDecimal.ZERO) >= 0);
            assertEquals(new BigDecimal("0.00"), remaining);
        } finally {
            pool.shutdownNow();
        }
    }

    private Account account(Long userId, String balance) {
        Account account = new Account();
        account.setUserId(userId);
        account.setCustomerId(userId);
        account.setAccountNumber("88" + String.format("%010d", userId));
        account.setType("SAVINGS");
        account.setBalance(new BigDecimal(balance));
        return account;
    }
}
