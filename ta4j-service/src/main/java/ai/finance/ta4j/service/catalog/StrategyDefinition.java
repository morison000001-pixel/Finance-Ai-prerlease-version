package ai.finance.ta4j.service.catalog;

import java.util.List;

public record StrategyDefinition(
        String id,
        String name,
        String description,
        List<String> indicators,
        String targetMarket,
        String riskLevel,
        StrategyPerformance performance,
        List<String> tags
) {
}
