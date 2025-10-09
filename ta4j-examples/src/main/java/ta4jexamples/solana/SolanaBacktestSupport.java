package ta4jexamples.solana;

import org.ta4j.core.Bar;
import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBar;
import org.ta4j.core.BaseBarSeriesBuilder;
import org.ta4j.core.Strategy;
import org.ta4j.core.Trade;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.backtest.BarSeriesManager;
import org.ta4j.core.criteria.pnl.GrossReturnCriterion;
import org.ta4j.core.criteria.pnl.NetProfitCriterion;
import org.ta4j.core.num.DoubleNumFactory;
import org.ta4j.core.num.Num;
import org.ta4j.core.num.NumFactory;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.Files;
import java.time.Duration;
import java.time.Instant;
import java.time.Period;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.temporal.ChronoUnit;
import java.time.temporal.TemporalAmount;
import java.time.format.DateTimeParseException;
import java.util.Comparator;
import java.util.Locale;
import java.util.Objects;
import java.util.Optional;
import java.util.OptionalDouble;
import java.util.logging.Level;
import java.util.logging.Logger;
import java.util.stream.Stream;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import ta4jexamples.solana.ml.MlTelemetry;

/**
 * Shared utilities for scalper backtest entry points.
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

    static String resolveSymbol(String[] args, Logger logger) {
        String fallback = "SOLUSDT";
        if (args == null) {
            return fallback;
        }
        for (int i = 0; i < args.length; i++) {
            String arg = args[i];
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            String value = null;
            if (trimmed.startsWith("--symbol=")) {
                value = trimmed.substring("--symbol=".length());
            } else if ("--symbol".equals(trimmed) && i + 1 < args.length) {
                value = args[++i];
            }
            if (value == null) {
                continue;
            }
            value = value.trim();
            if (value.isEmpty()) {
                logger.warning("--symbol argument provided without a value; defaulting to SOLUSDT.");
                return fallback;
            }
            return value.toUpperCase(Locale.ROOT);
        }
        return fallback;
    }

    static BarSeries loadSeries(DataSource source, BinanceKlinesClient client, String symbol,
                                ZonedDateTime start, ZonedDateTime end, int expectedBars, Logger logger,
                                Optional<Path> csvDataset) {
        if (source == DataSource.SYNTHETIC) {
            return SyntheticBarSeriesGenerator.generate(symbol, start, Duration.ofMinutes(1), expectedBars);
        }

        if (csvDataset.isPresent()) {
            BarSeries csvSeries = loadSeriesFromCsv(symbol, csvDataset.get(), start, end, logger);
            if (!csvSeries.isEmpty()) {
                return csvSeries;
            }
            logger.warning(() -> "CSV dataset " + csvDataset.get() + " produced no bars; attempting Binance fetch.");
        }

        BarSeries liveSeries = client.loadSeries(symbol, BinanceKlinesClient.Interval.MINUTE_1, start, end);
        if (!liveSeries.isEmpty()) {
            return liveSeries;
        }

        if (csvDataset.isPresent()) {
            logger.warning("No bars returned from Binance; retrying with CSV dataset fallback.");
            BarSeries csvSeries = loadSeriesFromCsv(symbol, csvDataset.get(), start, end, logger);
            if (!csvSeries.isEmpty()) {
                return csvSeries;
            }
        }

        logger.warning("No bars returned from Binance or CSV; falling back to synthetic data.");
        return SyntheticBarSeriesGenerator.generate(symbol, start, Duration.ofMinutes(1), expectedBars);
    }

    static Optional<Path> resolveDatasetPath(String[] args, Logger logger, String symbol,
                                             BinanceKlinesClient.Interval interval) {
        if (args == null) {
            return findMergedDataset(symbol, interval, logger);
        }
        for (int i = 0; i < args.length; i++) {
            String arg = args[i];
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            String value = null;
            if (trimmed.startsWith("--dataset=")) {
                value = trimmed.substring("--dataset=".length()).trim();
            } else if ("--dataset".equals(trimmed) && i + 1 < args.length) {
                value = args[++i];
            }

            if (value == null) {
                continue;
            }

            value = value.trim();
            if (value.isEmpty()) {
                logger.warning("--dataset argument supplied but no path provided; ignoring.");
                continue;
            }

            Path path = Paths.get(value);
            if (!Files.exists(path)) {
                logger.warning(() -> "CSV dataset path " + path + " does not exist; ignoring.");
                continue;
            }

            return Optional.of(path.toAbsolutePath().normalize());
        }
        return findMergedDataset(symbol, interval, logger);
    }

    private static Optional<Path> findMergedDataset(String symbol,
                                                    BinanceKlinesClient.Interval interval,
                                                    Logger logger) {
        if (symbol == null) {
            return Optional.empty();
        }
    Path workingDir = Path.of(System.getProperty("user.dir", "."));
    Path intervalDir = workingDir.resolve(Path.of("solana-datasets", "binance_archives",
        symbol.toUpperCase(Locale.ROOT), interval.getCode()));
        if (!Files.exists(intervalDir)) {
            return Optional.empty();
        }
        try (Stream<Path> stream = Files.list(intervalDir)) {
            String prefix = symbol.toUpperCase(Locale.ROOT) + "-" + interval.getCode().toUpperCase(Locale.ROOT);
            Optional<Path> candidate = stream
                    .filter(path -> Files.isRegularFile(path)
                            && path.getFileName().toString().toUpperCase(Locale.ROOT).startsWith(prefix)
                            && path.getFileName().toString().toLowerCase(Locale.ROOT).endsWith(".csv"))
                    .max(Comparator.naturalOrder());
            candidate.ifPresent(path -> logger.info(() -> "Using merged dataset " + path.toAbsolutePath()));
            return candidate;
        } catch (IOException ex) {
            logger.log(Level.WARNING, "Failed to scan merged dataset directory " + intervalDir, ex);
            return Optional.empty();
        }
    }

    static Optional<ZonedDateTime> resolveEndTime(String[] args, Logger logger) {
        if (args == null) {
            return Optional.empty();
        }
        for (int i = 0; i < args.length; i++) {
            String arg = args[i];
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            String value = null;
            if (trimmed.startsWith("--end=")) {
                value = trimmed.substring("--end=".length());
            } else if ("--end".equals(trimmed) && i + 1 < args.length) {
                value = args[++i];
            }

            if (value == null) {
                continue;
            }

            value = value.trim();
            if (value.isEmpty()) {
                logger.warning("--end argument supplied but no value provided; ignoring.");
                continue;
            }

            Optional<ZonedDateTime> parsed = parseEndValue(value, logger);
            if (parsed.isPresent()) {
                return parsed;
            }
        }
        return Optional.empty();
    }

    static Optional<String> resolveRunLabel(String[] args, Logger logger) {
        if (args == null) {
            return Optional.empty();
        }
        for (int i = 0; i < args.length; i++) {
            String arg = args[i];
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            String value = null;
            if (trimmed.startsWith("--run-label=")) {
                value = trimmed.substring("--run-label=".length());
            } else if ("--run-label".equals(trimmed) && i + 1 < args.length) {
                value = args[++i];
            }

            if (value == null) {
                continue;
            }

            String sanitized = sanitizeLabel(value);
            if (sanitized.isEmpty()) {
                logger.warning(() -> "Run label provided but no valid characters after sanitization; ignoring.");
                continue;
            }
            return Optional.of(sanitized);
        }
        return Optional.empty();
    }

    private static String sanitizeLabel(String raw) {
        String trimmed = raw == null ? "" : raw.trim().toLowerCase(Locale.ROOT);
        if (trimmed.isEmpty()) {
            return "";
        }
        String collapsed = trimmed.replaceAll("[^a-z0-9-_]+", "-");
        collapsed = collapsed.replaceAll("-+", "-");
        collapsed = collapsed.replaceAll("^[-_]+|[-_]+$", "");
        return collapsed;
    }

    private static Optional<ZonedDateTime> parseEndValue(String value, Logger logger) {
        try {
            return Optional.of(ZonedDateTime.parse(value));
        } catch (DateTimeParseException ignored) {
            // fall through
        }

        try {
            LocalDateTime dateTime = LocalDateTime.parse(value);
            return Optional.of(dateTime.atZone(ZoneOffset.UTC));
        } catch (DateTimeParseException ignored) {
            // fall through
        }

        try {
            LocalDate date = LocalDate.parse(value);
            return Optional.of(date.plusDays(1).atStartOfDay(ZoneOffset.UTC));
        } catch (DateTimeParseException ignored) {
            // fall through
        }

        logger.warning(() -> "Unable to parse --end value '" + value + "'; ignoring.");
        return Optional.empty();
    }

    private static BarSeries loadSeriesFromCsv(String symbol, Path csvPath, ZonedDateTime start, ZonedDateTime end,
                                               Logger logger) {
        if (!Files.exists(csvPath)) {
            logger.warning(() -> "CSV dataset path " + csvPath + " does not exist.");
            return new BaseBarSeriesBuilder()
                    .withName(symbol + "-CSV-empty")
                    .withNumFactory(DoubleNumFactory.getInstance())
                    .build();
        }

        var builder = new BaseBarSeriesBuilder()
                .withName(symbol + "-CSV")
        .withNumFactory(DoubleNumFactory.getInstance());
    var series = builder.build();
        NumFactory numFactory = series.numFactory();

        long rows = 0;
        try (BufferedReader reader = Files.newBufferedReader(csvPath, StandardCharsets.UTF_8)) {
            String line = reader.readLine(); // skip header
            if (line == null) {
                logger.warning(() -> "CSV dataset " + csvPath + " is empty.");
                return series;
            }
            while ((line = reader.readLine()) != null) {
                String[] parts = line.split(",");
                if (parts.length < 7) {
                    logger.log(Level.FINE, "Skipping malformed CSV row: {0}", line);
                    continue;
                }
                ZonedDateTime barEnd;
                try {
                    barEnd = ZonedDateTime.parse(parts[0]);
                } catch (Exception ex) {
                    logger.log(Level.FINE, "Unable to parse timestamp in CSV row", ex);
                    continue;
                }
                if (barEnd.isBefore(start)) {
                    continue;
                }
                if (barEnd.isAfter(end)) {
                    break;
                }

                if (!series.isEmpty()) {
                    Instant lastEnd = series.getBar(series.getEndIndex()).getEndTime();
                    if (!barEnd.toInstant().isAfter(lastEnd)) {
                        logger.log(Level.FINEST,
                                "Skipping non-increasing bar at {0} (last end {1})",
                                new Object[]{barEnd, lastEnd});
                        continue;
                    }
                }

                var endInstant = barEnd.toInstant();
                var beginInstant = endInstant.minus(Duration.ofMinutes(1));

                Num open = numFactory.numOf(parts[1]);
                Num high = numFactory.numOf(parts[2]);
                Num low = numFactory.numOf(parts[3]);
                Num close = numFactory.numOf(parts[4]);
                Num volume = numFactory.numOf(parts[5]);
                long trades;
                try {
                    trades = Long.parseLong(parts[6]);
                } catch (NumberFormatException ex) {
                    logger.log(Level.FINE, "Unable to parse trade count in CSV row", ex);
                    trades = 0L;
                }
                Num amount = close.multipliedBy(volume);

                series.addBar(new BaseBar(Duration.ofMinutes(1), beginInstant, endInstant, open, high, low, close,
                        volume, amount, trades));
                rows++;
            }
        } catch (IOException ex) {
            logger.log(Level.WARNING, "Failed to load bars from CSV dataset", ex);
            return series;
        }
    logger.info(String.format(Locale.US,
        "Loaded %d one-minute bars from CSV dataset %s for %s spanning %s -> %s",
        rows,
        csvPath.toAbsolutePath(),
        symbol,
        start,
        end));
        return series;
    }

    static TradingRecord executeAndReport(BarSeries series, Strategy strategy, Logger logger) {
        return executeAndReport(series, strategy, logger, null);
    }

    static TradingRecord executeAndReport(BarSeries series, Strategy strategy, Logger logger, MlTelemetry telemetry) {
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

        if (telemetry != null) {
            var snapshot = telemetry.snapshot();
            System.out.println("ML gate telemetry:");
            System.out.printf(Locale.US, "  total evaluations: %d%n", snapshot.totalEvaluations());
            System.out.printf(Locale.US, "    approvals: %d%n", snapshot.approvals());
            System.out.printf(Locale.US, "    rejections: %d%n", snapshot.rejections());
            System.out.printf(Locale.US, "    NaN pass-through: %d%n", snapshot.nanPassThrough());
            System.out.printf(Locale.US, "    bypassed: %d%n", snapshot.bypassed());
            System.out.printf(Locale.US, "    scored evaluations: %d%n", snapshot.scoredEvaluations());
            System.out.printf(Locale.US, "  average probability: %s%n", formatOptional(snapshot.averageProbability()));
            System.out.printf(Locale.US, "  min probability: %s%n", formatOptional(snapshot.minProbability()));
            System.out.printf(Locale.US, "  max probability: %s%n", formatOptional(snapshot.maxProbability()));
            System.out.printf(Locale.US, "  approval rate: %s%n", formatPercent(snapshot.approvalRate()));
            System.out.printf(Locale.US, "  rejection rate: %s%n", formatPercent(snapshot.rejectionRate()));

            if (logger != null) {
                logger.info(() -> String.format(Locale.US,
                        "ML gate evaluated %d trades (approved=%d, rejected=%d, nan=%d, bypassed=%d, thresholded=%d, avgProb=%s, minProb=%s, maxProb=%s, approvalRate=%s, rejectionRate=%s)",
                        snapshot.totalEvaluations(),
                        snapshot.approvals(),
                        snapshot.rejections(),
                        snapshot.nanPassThrough(),
                        snapshot.bypassed(),
                        snapshot.scoredEvaluations(),
                        formatOptional(snapshot.averageProbability()),
                        formatOptional(snapshot.minProbability()),
                        formatOptional(snapshot.maxProbability()),
                        formatPercent(snapshot.approvalRate()),
                        formatPercent(snapshot.rejectionRate())));
            }
        }

        return record;
    }

    private static String formatOptional(OptionalDouble optional) {
        return optional.isPresent() ? String.format(Locale.US, "%.4f", optional.getAsDouble()) : "n/a";
    }

    private static String formatPercent(OptionalDouble optional) {
        return optional.isPresent() ? String.format(Locale.US, "%.2f%%", optional.getAsDouble() * 100d) : "n/a";
    }

    static Optional<Path> resolveModelPath(String[] args, Logger logger) {
        if (args == null) {
            return resolveDefaultModelPath(logger);
        }
        for (String arg : args) {
            if (arg == null) {
                continue;
            }
            String trimmed = arg.trim();
            if (trimmed.startsWith("--ml-model=")) {
                String path = trimmed.substring("--ml-model=".length());
                if (!path.isBlank()) {
                    Path resolved = Paths.get(path).toAbsolutePath().normalize();
                    if (!Files.exists(resolved)) {
                        logger.warning(() -> "ML model path provided but file does not exist: " + resolved);
                        return Optional.empty();
                    }
                    return Optional.of(resolved);
                }
            }
        }
        return resolveDefaultModelPath(logger);
    }

    private static Optional<Path> resolveDefaultModelPath(Logger logger) {
        Path defaultPath = Paths.get("ml", "models", "solana_scalper_xgb.json");
        if (Files.exists(defaultPath)) {
            Path normalized = defaultPath.toAbsolutePath().normalize();
            logger.info(() -> "Using default ML model at " + normalized);
            return Optional.of(normalized);
        }
        logger.warning(() -> "No ML model argument provided and default model not found at "
                + defaultPath.toAbsolutePath().normalize());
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
