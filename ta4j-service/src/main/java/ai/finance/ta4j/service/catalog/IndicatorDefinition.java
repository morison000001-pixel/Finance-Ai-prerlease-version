package ai.finance.ta4j.service.catalog;

import java.util.List;

public record IndicatorDefinition(
        String id,
        String name,
        String category,
        String description,
        List<String> defaultTimeframes,
        List<String> signalTypes,
        List<String> tags,
        IndicatorAvailability availability,
        String dataset
) {
}
