package ai.finance.ta4j.service.catalog;

import java.time.OffsetDateTime;
import java.util.List;

public record IndicatorExplorerSnapshot(
        OffsetDateTime updatedAt,
        String datasetVersion,
        List<IndicatorDefinition> indicators,
        List<StrategyDefinition> strategies
) {
}
