package ai.finance.ta4j.service.web;

import ai.finance.ta4j.service.catalog.IndicatorCatalogService;
import ai.finance.ta4j.service.catalog.IndicatorCatalogService.CatalogQuery;
import ai.finance.ta4j.service.catalog.IndicatorCatalogService.SignalExecutionRequest;
import ai.finance.ta4j.service.catalog.IndicatorCatalogService.SignalExecutionResponse;
import ai.finance.ta4j.service.catalog.IndicatorExplorerSnapshot;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping
public class IndicatorCatalogController {

    private final IndicatorCatalogService catalogService;

    public IndicatorCatalogController(IndicatorCatalogService catalogService) {
        this.catalogService = catalogService;
    }

    @GetMapping(path = "/catalog/indicators")
    public IndicatorExplorerSnapshot getCatalog(@RequestParam MultiValueMap<String, String> params) {
        CatalogQuery query = CatalogQuery.from(params.toSingleValueMap());
        return catalogService.getSnapshot(query);
    }

    @PostMapping(path = "/signals/execute")
    public ResponseEntity<SignalExecutionResponse> executeSignal(@Valid @RequestBody ExecuteSignalPayload payload) {
    SignalExecutionRequest request = new SignalExecutionRequest(
                payload.indicatorId(),
                payload.timeframe(),
                payload.symbol(),
                payload.parameters()
        );
    SignalExecutionResponse response = catalogService.executeSignal(request);
    return ResponseEntity.status(HttpStatus.ACCEPTED).body(response);
    }

    public record ExecuteSignalPayload(
            @NotBlank String indicatorId,
            @NotBlank String timeframe,
            @NotBlank String symbol,
            java.util.Map<String, Object> parameters
    ) {
    }
}
