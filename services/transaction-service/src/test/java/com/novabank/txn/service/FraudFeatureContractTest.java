package com.novabank.txn.service;

import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Pattern;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class FraudFeatureContractTest {
    @Test
    void javaPayloadNamesAndOrderMatchPythonModelFeatures() throws Exception {
        Path app = Path.of("").toAbsolutePath();
        while (app != null && !Files.exists(app.resolve("ml-fraud/app.py"))) app = app.getParent();
        assertTrue(app != null, "Could not find ml-fraud/app.py from test working directory");

        String source = Files.readString(app.resolve("ml-fraud/app.py"));
        var matcher = Pattern.compile("FEATURES\\s*=\\s*\\[(.*?)]", Pattern.DOTALL).matcher(source);
        assertTrue(matcher.find(), "Python FEATURES list not found");
        var featureNames = Pattern.compile("['\\\"]([a-zA-Z0-9_]+)['\\\"]")
                .matcher(matcher.group(1));
        var pythonFeatures = new java.util.ArrayList<String>();
        while (featureNames.find()) pythonFeatures.add(featureNames.group(1));

        var payload = TransferService.fraudFeaturePayload(
                java.math.BigDecimal.ONE, 12, 1, 0, "IMPS", 1);
        assertEquals(pythonFeatures, TransferService.FRAUD_FEATURES);
        assertEquals(pythonFeatures, new java.util.ArrayList<>(payload.keySet()));
        assertEquals(1, payload.get("international"));
    }
}
