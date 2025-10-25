package ai.finance.ta4j.service.catalog;

public record StrategyPerformance(
        double cagr,
        double maxDrawdown,
        double sharpe,
        Integer sampleSize,
        String timeframe
) {
}
