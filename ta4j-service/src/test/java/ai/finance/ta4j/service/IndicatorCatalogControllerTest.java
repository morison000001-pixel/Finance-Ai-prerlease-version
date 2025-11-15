/*
 * MIT License
 *
 * Copyright (c) 2025 Finance-AI Contributors
 * (Based on Ta4j, Copyright (c) 2017-2025 Ta4j Organization & respective
 * authors)
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy of
 * this software and associated documentation files (the "Software"), to deal in
 * the Software without restriction, including without limitation the rights to
 * use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
 * the Software, and to permit persons to whom the Software is furnished to do so,
 * subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
 * FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
 * COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
 * IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
 * CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 */
package ai.finance.ta4j.service;

import static org.assertj.core.api.Assertions.assertThat;

import ai.finance.ta4j.service.catalog.IndicatorExplorerSnapshot;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.http.ResponseEntity;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class IndicatorCatalogControllerTest {

    @LocalServerPort
    private int port;

    @Autowired
    private TestRestTemplate restTemplate;

    @Test
    void getCatalogReturnsIndicatorsAndStrategies() {
        String url = "http://localhost:" + port + "/catalog/indicators";
        IndicatorExplorerSnapshot response = restTemplate.getForObject(url, IndicatorExplorerSnapshot.class);
        assertThat(response).isNotNull();
        assertThat(response.indicators()).isNotEmpty();
        assertThat(response.strategies()).isNotEmpty();
    }

    @Test
    void getCatalogAppliesFilters() {
        String url = "http://localhost:" + port + "/catalog/indicators?category=%D8%B1%D9%88%D9%86%D8%AF";
        IndicatorExplorerSnapshot response = restTemplate.getForObject(url, IndicatorExplorerSnapshot.class);
        assertThat(response).isNotNull();
        assertThat(response.indicators()).extracting(it -> it.category()).containsOnly("روند");
    }

    @Test
    void executeSignalAcceptsRequests() {
        String url = "http://localhost:" + port + "/signals/execute";
        Map<String, Object> payload = Map.of("indicatorId", "ta.sma_cross.v1", "timeframe", "1H", "symbol", "BTCUSDT");
        ResponseEntity<SignalResponse> response = restTemplate.postForEntity(url, payload, SignalResponse.class);
        assertThat(response.getStatusCode().is2xxSuccessful()).isTrue();
        assertThat(response.getBody()).isNotNull();
        assertThat(response.getBody().status()).isEqualTo("accepted");
    }

    record SignalResponse(String jobId, String status) {
    }
}
