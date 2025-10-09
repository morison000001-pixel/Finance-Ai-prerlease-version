package ta4jexamples.solana;

import org.ta4j.core.Bar;
import org.ta4j.core.Position;
import org.ta4j.core.Trade;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.num.Num;
import org.ta4j.core.num.NumFactory;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.logging.Logger;

/**
 * Exports feature snapshots for each executed trade so the ML pipeline can train
 * a classifier on identical indicator state that the rules consumed.
 */
final class SolanaFeatureLogger {

    private static final DateTimeFormatter FILE_NAME_FORMAT = DateTimeFormatter
        .ofPattern("yyyyMMdd_HHmmss")
        .withZone(ZoneOffset.UTC);

    private SolanaFeatureLogger() {
    }

    static void exportTradeDataset(String symbol,
                                   SolanaStrategyFactory.SolanaScalperContext context,
                                   TradingRecord record,
                                   Path outputDirectory,
                                   String runLabel,
                                   Logger logger) throws IOException {
        Objects.requireNonNull(context, "context");
        Objects.requireNonNull(record, "record");
        Objects.requireNonNull(outputDirectory, "outputDirectory");
        Objects.requireNonNull(logger, "logger");

        List<Position> positions = record.getPositions();
        if (positions.isEmpty()) {
            logger.warning("No closed positions to export; skipping feature dump.");
            return;
        }

        Instant lastBarEnd = context.baseSeries()
                .getBar(context.baseSeries().getEndIndex())
                .getEndTime();
        String baseName = buildBaseName(symbol, runLabel, "scalper_trades", lastBarEnd);
    Path outputFile = ArtifactRotation.resolveUniqueFile(outputDirectory, baseName, "csv", logger);

        try (BufferedWriter writer = Files.newBufferedWriter(outputFile, StandardCharsets.UTF_8,
                StandardOpenOption.CREATE_NEW)) {
            writer.write(header());
            writer.newLine();

            NumFactory numFactory = context.numFactory();
            Num one = numFactory.one();
            Num hundred = numFactory.hundred();

            for (Position position : positions) {
                if (!position.isClosed()) {
                    continue;
                }
                Trade entry = position.getEntry();
                Trade exit = position.getExit();
                int entryIndex = entry.getIndex();
                int exitIndex = exit.getIndex();
                Bar entryBar = context.baseSeries().getBar(entryIndex);
                Bar exitBar = context.baseSeries().getBar(exitIndex);

                Num close = context.close().getValue(entryIndex);
                Num emaFast = context.emaFast1m().getValue(entryIndex);
                Num emaSlow = context.emaSlow1m().getValue(entryIndex);
                Num rsi = context.rsi().getValue(entryIndex);
                Num vwap = context.vwap().getValue(entryIndex);
                Num upperBand = context.upperBand().getValue(entryIndex);
                Num lowerBand = context.lowerBand().getValue(entryIndex);
                Num volume = context.volumeIndicator().getValue(entryIndex);
                Num volumeSma = context.volumeSma().getValue(entryIndex);
                Num volumeThreshold = context.volumeThreshold().getValue(entryIndex);
                Num atr = context.atr().getValue(entryIndex);
                Num atrPercent = context.atrPercent().getValue(entryIndex);
                Num atrThreshold = context.atrThreshold().getValue(entryIndex);
                Num trendFast = context.trendFastMTF().getValue(entryIndex);
                Num trendSlow = context.trendSlowMTF().getValue(entryIndex);
                Num impulseFast = context.impulseFastMTF().getValue(entryIndex);
                Num impulseSlow = context.impulseSlowMTF().getValue(entryIndex);
                Num haClose = context.haCloseMTF().getValue(entryIndex);
                Num haOpen = context.haOpenMTF().getValue(entryIndex);

                boolean volumeOk = greaterThan(volume, volumeThreshold);
                boolean volatilityOk = greaterThanOrEqual(atrPercent, atrThreshold);
                boolean trendLong = greaterThan(trendFast, trendSlow);
                boolean impulseLong = greaterThan(impulseFast, impulseSlow);
                boolean biasLong = greaterThan(haClose, haOpen);
                boolean priceAboveVwapBand = greaterThan(close, upperBand);
                boolean priceBelowVwapBand = lessThan(close, lowerBand);
                boolean rsiAboveBuy = greaterThan(rsi, numFactory.numOf(context.rsiBuyThreshold()));
                boolean rsiBelowSell = lessThan(rsi, numFactory.numOf(context.rsiSellThreshold()));

                int barsHeld = Math.max(1, exitIndex - entryIndex);
                Num grossReturn = position.getGrossReturn(context.baseSeries()).minus(one);
                Num profit = position.getProfit();
                double grossReturnPct = grossReturn.multipliedBy(hundred).doubleValue();
                int profitable = profit.isGreaterThan(numFactory.zero()) ? 1 : 0;
                int rsiBuyThreshold = (int) Math.round(context.rsiBuyThreshold());
                int rsiSellThreshold = (int) Math.round(context.rsiSellThreshold());

        String line = String.format(Locale.US,
            "%s,%s,%s,%d,%d,%d,%.8f,%.8f,%.8f,%.4f,%.8f,%.8f,%.8f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.4f,%d",
                        entryBar.getEndTime(),
                        exitBar.getEndTime(),
                        entry.getType(),
                        entryIndex,
                        exitIndex,
                        barsHeld,
                        close.doubleValue(),
                        emaFast.doubleValue(),
                        emaSlow.doubleValue(),
                        rsi.doubleValue(),
                        vwap.doubleValue(),
                        upperBand.doubleValue(),
                        lowerBand.doubleValue(),
                        volume.doubleValue(),
                        volumeSma.doubleValue(),
                        volumeThreshold.doubleValue(),
                        atr.doubleValue(),
                        atrPercent.doubleValue(),
                        atrThreshold.doubleValue(),
                        trendFast.doubleValue(),
                        trendSlow.doubleValue(),
                        impulseFast.doubleValue(),
                        impulseSlow.doubleValue(),
                        haClose.doubleValue(),
                        haOpen.doubleValue(),
                        boolToInt(volumeOk),
                        boolToInt(volatilityOk),
                        boolToInt(trendLong),
                        boolToInt(impulseLong),
                        boolToInt(biasLong),
                        boolToInt(priceAboveVwapBand),
                        boolToInt(priceBelowVwapBand),
                        rsiBuyThreshold,
                        rsiSellThreshold,
                        boolToInt(rsiAboveBuy),
                        boolToInt(rsiBelowSell),
                        grossReturnPct,
                        profitable);
                writer.write(line);
                writer.newLine();
            }
        }

        logger.info(() -> "Exported trade feature dataset to " + outputFile.toAbsolutePath());
    }

    private static String buildBaseName(String symbol,
                                        String runLabel,
                                        String suffix,
                                        Instant timestamp) {
        StringBuilder builder = new StringBuilder(symbol.toLowerCase(Locale.ROOT));
        String sanitizedLabel = sanitizeLabel(runLabel);
        if (!sanitizedLabel.isEmpty()) {
            builder.append('_').append(sanitizedLabel);
        }
        builder.append('_').append(suffix).append('_').append(FILE_NAME_FORMAT.format(timestamp));
        return builder.toString();
    }

    private static String sanitizeLabel(String label) {
        if (label == null) {
            return "";
        }
        String trimmed = label.trim().toLowerCase(Locale.ROOT);
        if (trimmed.isEmpty()) {
            return "";
        }
        String collapsed = trimmed.replaceAll("[^a-z0-9-_]+", "-");
        collapsed = collapsed.replaceAll("-+", "-");
        collapsed = collapsed.replaceAll("^[-_]+|[-_]+$", "");
        return collapsed;
    }

    private static String header() {
        return String.join(",",
                "entry_time_iso",
                "exit_time_iso",
                "side",
                "entry_index",
                "exit_index",
                "bars_held",
                "close",
                "ema_fast",
                "ema_slow",
                "rsi",
                "vwap",
                "upper_band",
                "lower_band",
                "volume",
                "volume_sma",
                "volume_threshold",
                "atr",
                "atr_percent",
                "atr_threshold",
                "trend_fast_mtf",
                "trend_slow_mtf",
                "impulse_fast_mtf",
                "impulse_slow_mtf",
                "ha_close_mtf",
                "ha_open_mtf",
                "volume_ok",
                "volatility_ok",
                "trend_long",
                "impulse_long",
                "bias_long",
                "price_above_vwap_band",
                "price_below_vwap_band",
                "rsi_buy_threshold",
                "rsi_sell_threshold",
                "rsi_above_buy",
                "rsi_below_sell",
                "gross_return_pct",
                "is_profitable");
    }

    private static boolean greaterThan(Num left, Num right) {
        return left != null && right != null && left.isGreaterThan(right);
    }

    private static boolean greaterThanOrEqual(Num left, Num right) {
        return left != null && right != null && (left.isGreaterThan(right) || left.isEqual(right));
    }

    private static boolean lessThan(Num left, Num right) {
        return left != null && right != null && left.isLessThan(right);
    }

    private static int boolToInt(boolean value) {
        return value ? 1 : 0;
    }
}
