package ta4jexamples.solana;

import org.ta4j.core.Bar;
import org.ta4j.core.BarSeries;
import org.ta4j.core.Strategy;
import org.ta4j.core.Trade;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.backtest.BarSeriesManager;
import org.ta4j.core.criteria.pnl.GrossReturnCriterion;
import org.ta4j.core.criteria.pnl.NetProfitCriterion;
import org.ta4j.core.num.Num;
import org.ta4j.core.num.NumFactory;

import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Duration;
import java.time.Period;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.temporal.ChronoUnit;
import java.time.temporal.TemporalAmount;
import java.util.Locale;
import java.util.Objects;
import java.util.Optional;
import java.util.logging.Logger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Shared utilities for SOL/USDT backtest entry points.
 */
final class SolanaBacktestSupport {

    private SolanaBacktestSupport() {
    }

    static LookbackWindow resolveLookback(String[] args, Logger logger) {
        return LookbackWindow.fromArgs(args, logger);
    }

    static DataSource resolveDataSource(String[] args) {
        return DataSource.fromArgs(args);
    }

    static BarSeries loadSeries(DataSource source, BinanceKlinesClient client, ZonedDateTime start, ZonedDateTime end,
                                int expectedBars, Logger logger) {
        if (source == DataSource.SYNTHETIC) {
            return SyntheticBarSeriesGenerator.generate("SOLUSDT", start, Duration.ofMinutes(1), expectedBars);
        }

        BarSeries liveSeries = client.loadSeries("SOLUSDT", BinanceKlinesClient.Interval.MINUTE_1, start, end);
        if (!liveSeries.isEmpty()) {
            return liveSeries;
        }

        logger.warning("No bars returned from Binance; falling back to synthetic data.");
        return SyntheticBarSeriesGenerator.generate("SOLUSDT", start, Duration.ofMinutes(1), expectedBars);
    }

    static TradingRecord executeAndReport(BarSeries series, Strategy strategy, Logger logger) {
        BarSeriesManager manager = new BarSeriesManager(series);
        TradingRecord record = manager.run(strategy, Trade.TradeType.BUY, series.numFactory().numOf(1000));

        Bar firstBar = series.getBar(series.getBeginIndex());
        Bar lastBar = series.getBar(series.getEndIndex());
        Duration datasetDuration = Duration.between(firstBar.getBeginTime(), lastBar.getEndTime());

        logger.info(() -> "Finished backtest with " + record.getPositionCount() + " closed positions.");

        var netProfit = new NetProfitCriterion();
        var grossReturn = new GrossReturnCriterion();
        Num netReturn = netProfit.calculate(series, record);
        Num gross = grossReturn.calculate(series, record);

        System.out.printf("Dataset window: %s -> %s (%d bars ~ %.2f days)%n",
                firstBar.getBeginTime(),
                lastBar.getEndTime(),
                series.getBarCount(),
                datasetDuration.toMinutes() / (60d * 24d));
        System.out.printf("Base timeframe: %s%n", firstBar.getTimePeriod());

        NumFactory numFactory = series.numFactory();
        Num totalWinPnL = numFactory.zero();
        Num totalLossPnL = numFactory.zero();
        Num totalWinReturn = numFactory.zero();
        Num totalLossReturn = numFactory.zero();
        int winningPositions = 0;
        int losingPositions = 0;
        int breakevenPositions = 0;
        int maxConsecutiveLosses = 0;
        int currentConsecutiveLosses = 0;

        System.out.println("Trade log:");

        for (var position : record.getPositions()) {
            if (!position.isClosed()) {
                continue;
            }
            Trade entry = position.getEntry();
            Trade exit = position.getExit();
            Trade.TradeType side = entry.getType();
            Num tradeProfit = position.getProfit();
            Num tradeReturn = position.getGrossReturn(series).minus(numFactory.one());
            var entryTime = series.getBar(entry.getIndex()).getEndTime();
            var exitTime = series.getBar(exit.getIndex()).getEndTime();

            System.out.printf(Locale.US,
                    "%s | entry %s -> exit %s | bars held: %d | pnl: %s | return: %.2f%%%n",
                    side,
                    entryTime,
                    exitTime,
                    exit.getIndex() - entry.getIndex(),
                    tradeProfit,
                    tradeReturn.multipliedBy(numFactory.hundred()).doubleValue());

            if (tradeProfit.isPositive()) {
                winningPositions++;
                currentConsecutiveLosses = 0;
                totalWinPnL = totalWinPnL.plus(tradeProfit);
                totalWinReturn = totalWinReturn.plus(tradeReturn);
            } else if (tradeProfit.isNegative()) {
                losingPositions++;
                currentConsecutiveLosses++;
                if (currentConsecutiveLosses > maxConsecutiveLosses) {
                    maxConsecutiveLosses = currentConsecutiveLosses;
                }
                totalLossPnL = totalLossPnL.plus(tradeProfit.abs());
                totalLossReturn = totalLossReturn.plus(tradeReturn.abs());
            } else {
                breakevenPositions++;
                currentConsecutiveLosses = 0;
            }
        }

        Num avgWinPnL = winningPositions > 0
                ? totalWinPnL.dividedBy(numFactory.numOf(winningPositions))
                : numFactory.zero();
        Num avgLossPnL = losingPositions > 0
                ? totalLossPnL.dividedBy(numFactory.numOf(losingPositions))
                : numFactory.zero();
        Num avgWinReturn = winningPositions > 0
                ? totalWinReturn.dividedBy(numFactory.numOf(winningPositions))
                : numFactory.zero();
        Num avgLossReturn = losingPositions > 0
                ? totalLossReturn.dividedBy(numFactory.numOf(losingPositions))
                : numFactory.zero();

        Double rewardRisk = null;
        if (!avgLossReturn.isZero()) {
            rewardRisk = avgWinReturn.dividedBy(avgLossReturn).doubleValue();
        }

        System.out.printf("Net profit: %s%n", netReturn);
        System.out.printf("Gross return: %s%n", gross);
        System.out.printf("Winning trades: %d, Losing trades: %d, Break-even trades: %d%n",
                winningPositions, losingPositions, breakevenPositions);
        if (winningPositions > 0) {
            System.out.printf("Average win: %s (%.2f%%)%n",
                    avgWinPnL,
                    avgWinReturn.multipliedBy(numFactory.hundred()).doubleValue());
        }
        if (losingPositions > 0) {
            System.out.printf("Average loss: %s (%.2f%%)%n",
                    avgLossPnL,
                    avgLossReturn.multipliedBy(numFactory.hundred()).doubleValue());
        }
        if (rewardRisk != null) {
            System.out.printf("Reward-to-risk ratio (avg win %% / avg loss %%): %.2f%n", rewardRisk);
        } else {
            System.out.println("Reward-to-risk ratio: undefined (no losing trades).");
        }
        System.out.printf("Max consecutive losses: %d%n", maxConsecutiveLosses);

        return record;
    }

    static Optional<Path> resolveModelPath(String[] args) {
        if (args == null) {
            return Optional.empty();
        }
        for (String arg : args) {
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            if (trimmed.startsWith("--ml-model=")) {
                String path = trimmed.substring("--ml-model=".length());
                if (!path.isBlank()) {
                    return Optional.of(Paths.get(path));
                }
            }
        }
        return Optional.empty();
    }

    static double resolveMlThreshold(String[] args, Logger logger, double defaultThreshold) {
        if (args == null) {
            return defaultThreshold;
        }
        for (String arg : args) {
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            if (trimmed.startsWith("--ml-threshold=")) {
                String value = trimmed.substring("--ml-threshold=".length());
                try {
                    double parsed = Double.parseDouble(value);
                    if (parsed <= 0 || parsed >= 1) {
                        logger.warning(() -> "ML threshold must be between 0 and 1; using default " + defaultThreshold);
                        return defaultThreshold;
                    }
                    return parsed;
                } catch (NumberFormatException ex) {
                    logger.warning(() -> "Unable to parse ML threshold '" + value + "'; using default " + defaultThreshold);
                    return defaultThreshold;
                }
            }
        }
        return defaultThreshold;
    }

    static ZonedDateTime defaultEndTime() {
        return ZonedDateTime.now(ZoneOffset.UTC).withSecond(0).withNano(0);
    }

    static long computeMinuteSpan(ZonedDateTime start, ZonedDateTime end) {
        return Math.max(1, ChronoUnit.MINUTES.between(start, end));
    }

    static class LookbackWindow {
        private static final Pattern RANGE_PATTERN = Pattern.compile("(?i)(\\d+)([a-z]+)");
        private static final String DEFAULT_SPEC = "14d";

        private final TemporalAmount amount;
        private final String description;

        private LookbackWindow(TemporalAmount amount, String description) {
            this.amount = amount;
            this.description = description;
        }

        static LookbackWindow fromArgs(String[] args, Logger logger) {
            String spec = findRangeSpec(args).toLowerCase(Locale.ROOT);
            Matcher matcher = RANGE_PATTERN.matcher(spec);
            if (!matcher.matches()) {
                logger.warning(() -> "Unrecognised range specification '" + spec + "', falling back to " + DEFAULT_SPEC);
                return defaultWindow();
            }
            int value = Integer.parseInt(matcher.group(1));
            String unit = matcher.group(2);
            if (value <= 0) {
                logger.warning(() -> "Range value must be positive; falling back to " + DEFAULT_SPEC);
                return defaultWindow();
            }
            switch (unit) {
                case "d":
                case "day":
                case "days":
                    return new LookbackWindow(Period.ofDays(value), value + " day(s)");
                case "w":
                case "week":
                case "weeks":
                    return new LookbackWindow(Period.ofWeeks(value), value + " week(s)");
                case "m":
                case "mo":
                case "month":
                case "months":
                    return new LookbackWindow(Period.ofMonths(value), value + " month(s)");
                case "y":
                case "yr":
                case "year":
                case "years":
                    return new LookbackWindow(Period.ofYears(value), value + " year(s)");
                case "h":
                case "hr":
                case "hrs":
                case "hour":
                case "hours":
                    return new LookbackWindow(Duration.ofHours(value), value + " hour(s)");
                default:
                    logger.warning(() -> "Unsupported range unit '" + unit + "', falling back to " + DEFAULT_SPEC);
                    return defaultWindow();
            }
        }

        TemporalAmount amount() {
            return amount;
        }

        String description() {
            return description;
        }

        private static LookbackWindow defaultWindow() {
            return new LookbackWindow(Period.ofDays(14), "14 day(s)");
        }

        private static String findRangeSpec(String[] args) {
            if (args != null) {
                for (String arg : args) {
                    if (arg == null) {
                        continue;
                    }
                    String trimmed = arg.trim();
                    if (trimmed.toLowerCase(Locale.ROOT).startsWith("--range=")) {
                        return trimmed.substring("--range=".length());
                    }
                    if (trimmed.toLowerCase(Locale.ROOT).startsWith("--lookback=")) {
                        return trimmed.substring("--lookback=".length());
                    }
                }
            }
            return DEFAULT_SPEC;
        }
    }

    enum DataSource {
        BINANCE,
        SYNTHETIC;

        static DataSource fromArgs(String[] args) {
            if (args == null || args.length == 0) {
                return BINANCE;
            }
            for (String arg : args) {
                if (arg == null) {
                    continue;
                }
                String normalized = arg.trim().toLowerCase(Locale.ROOT);
                if (Objects.equals(normalized, "--synthetic") || Objects.equals(normalized, "--offline")) {
                    return SYNTHETIC;
                }
            }
            return BINANCE;
        }
    }
}
