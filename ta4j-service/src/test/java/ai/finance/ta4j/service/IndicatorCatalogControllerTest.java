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
        assertThat(response.indicators())
                .extracting(it -> it.category())
                .containsOnly("روند");
    }

    @Test
    void executeSignalAcceptsRequests() {
        String url = "http://localhost:" + port + "/signals/execute";
        Map<String, Object> payload = Map.of(
                "indicatorId", "ta.sma_cross.v1",
                "timeframe", "1H",
                "symbol", "BTCUSDT"
        );
        ResponseEntity<SignalResponse> response = restTemplate.postForEntity(url, payload, SignalResponse.class);
        assertThat(response.getStatusCode().is2xxSuccessful()).isTrue();
        assertThat(response.getBody()).isNotNull();
        assertThat(response.getBody().status()).isEqualTo("accepted");
    }

    record SignalResponse(String jobId, String status) {
    }
}
