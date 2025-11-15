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
package ta4jexamples.solana;

import java.time.Duration;
import java.time.ZonedDateTime;
import java.util.Locale;
import java.util.Objects;
import java.util.Random;

import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBarSeriesBuilder;

/**
 * Generates synthetic minute bars when live market data is unavailable.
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

        var series = new BaseBarSeriesBuilder().withName(name).build();
        SyntheticProfile profile = profileFor(name);
        Random random = new Random(seedFor(name));
        double currentPrice = profile.basePrice();
        ZonedDateTime barStart = start;

        for (int i = 0; i < barCount; i++) {
            double open = currentPrice;
            double delta = (random.nextDouble() - 0.5) * profile.volatility();
            double close = Math.max(5.0, open * (1.0 + delta));
            double highBase = Math.max(open, close);
            double lowBase = Math.min(open, close);
            double high = Math.max(5.0, highBase * (1.0 + random.nextDouble() * 0.004));
            double low = Math.max(5.0, lowBase * (1.0 - random.nextDouble() * 0.004));
            double volume = profile.baseVolume() + random.nextDouble() * profile.baseVolume() * 0.7;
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

    private static SyntheticProfile profileFor(String rawName) {
        String name = rawName == null ? "" : rawName.toUpperCase(Locale.ROOT);
        if (name.contains("BTC")) {
            return new SyntheticProfile(30000.0, 950.0, 0.008);
        }
        if (name.contains("ETH")) {
            return new SyntheticProfile(2000.0, 1800.0, 0.012);
        }
        if (name.contains("SOL")) {
            return new SyntheticProfile(150.0, 3500.0, 0.012);
        }
        if (name.contains("XRP")) {
            return new SyntheticProfile(0.55, 120000.0, 0.025);
        }
        if (name.contains("DOGE")) {
            return new SyntheticProfile(0.2, 95000.0, 0.03);
        }
        if (name.contains("ADA")) {
            return new SyntheticProfile(0.5, 80000.0, 0.02);
        }
        return new SyntheticProfile(100.0, 5000.0, 0.015);
    }

    private static long seedFor(String rawName) {
        String base = Objects.requireNonNullElse(rawName, "synthetic");
        return 2025L ^ base.toUpperCase(Locale.ROOT).hashCode();
    }

    private record SyntheticProfile(double basePrice, double baseVolume, double volatility) {
    }
}
