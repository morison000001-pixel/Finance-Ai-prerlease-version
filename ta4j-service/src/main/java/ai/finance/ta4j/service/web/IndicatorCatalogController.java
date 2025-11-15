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
        SignalExecutionRequest request = new SignalExecutionRequest(payload.indicatorId(), payload.timeframe(),
                payload.symbol(), payload.parameters());
        SignalExecutionResponse response = catalogService.executeSignal(request);
        return ResponseEntity.status(HttpStatus.ACCEPTED).body(response);
    }

    public record ExecuteSignalPayload(@NotBlank String indicatorId, @NotBlank String timeframe,
            @NotBlank String symbol, java.util.Map<String, Object> parameters) {
    }
}
