package com.novabank.txn.service;

import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class AssistantGoldenEvaluationTest {
    @Test
    void goldenUtterancesMatchTheirExpectedIntents() throws Exception {
        Path repo = Path.of("").toAbsolutePath();
        while (repo != null && !Files.exists(repo.resolve("eval/golden/assistant_v1.csv"))) repo = repo.getParent();
        assertTrue(repo != null, "Could not find assistant golden evaluation CSV");

        AssistantService assistant = new AssistantService(null, null, null, "", "");
        var lines = Files.readAllLines(repo.resolve("eval/golden/assistant_v1.csv"));
        assertEquals(151, lines.size());
        for (String line : lines.subList(1, lines.size())) {
            String[] fields = line.split(",", 2);
            assertEquals(2, fields.length, "Invalid assistant golden CSV row");
            assertEquals(fields[1], assistant.classify(fields[0].toLowerCase(Locale.ROOT)).name(), fields[0]);
        }
    }
}
