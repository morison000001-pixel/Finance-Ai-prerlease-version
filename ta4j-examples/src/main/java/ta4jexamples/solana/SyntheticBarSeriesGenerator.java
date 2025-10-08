package ta4jexamples.solana;

import java.time.Duration;
import java.time.ZonedDateTime;
import java.util.Random;

import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBarSeriesBuilder;

/**
 * Generates synthetic SOL/USDT minute bars when live market data is unavailable.
 */
public final class SyntheticBarSeriesGenerator {

    private SyntheticBarSeriesGenerator() {
    }

    public static BarSeries generate(String name, ZonedDateTime start, Duration barDuration, int barCount) {
        if (barCount <= 0) {
            throw new IllegalArgumentException("barCount must be positive");
        }
        if (!barDuration.isPositive()) {
            throw new IllegalArgumentException("barDuration must be positive");
        }

        var series = new BaseBarSeriesBuilder()
                .withName(name)
                .build();

        Random random = new Random(2025);
        double currentPrice = 150.0;
        ZonedDateTime barStart = start;

        for (int i = 0; i < barCount; i++) {
            double open = currentPrice;
            double delta = (random.nextDouble() - 0.5) * 0.012; // +/- 0.6%
            double close = Math.max(5.0, open * (1.0 + delta));
            double highBase = Math.max(open, close);
            double lowBase = Math.min(open, close);
            double high = Math.max(5.0, highBase * (1.0 + random.nextDouble() * 0.004));
            double low = Math.max(5.0, lowBase * (1.0 - random.nextDouble() * 0.004));
            double volume = 3500 + random.nextDouble() * 2500;
            double typicalPrice = (open + close + high + low) / 4.0;
            double amount = typicalPrice * volume;
            long trades = 120 + random.nextInt(240);

            series.barBuilder()
                    .timePeriod(barDuration)
                    .beginTime(barStart.toInstant())
                    .endTime(barStart.plus(barDuration).toInstant())
                    .openPrice(open)
                    .highPrice(high)
                    .lowPrice(low)
                    .closePrice(close)
                    .volume(volume)
                    .amount(amount)
                    .trades(trades)
                    .add();

            currentPrice = close;
            barStart = barStart.plus(barDuration);
        }

        return series;
    }
}
