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

import org.ta4j.core.Bar;
import org.ta4j.core.BarSeries;
import org.ta4j.core.Position;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.num.Num;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.logging.Logger;

final class SolanaChartExporter {

    private static final DateTimeFormatter FILE_NAME_FORMAT = DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss")
            .withZone(ZoneOffset.UTC);

    private SolanaChartExporter() {
    }

    static void exportSeriesWithSignals(String symbol, BarSeries series, TradingRecord record, Path outputDirectory,
            String runLabel, Logger logger) throws IOException {
        Objects.requireNonNull(series, "series");
        Objects.requireNonNull(record, "record");
        Objects.requireNonNull(outputDirectory, "outputDirectory");
        Objects.requireNonNull(logger, "logger");

        if (series.isEmpty()) {
            logger.warning("Cannot export chart data from an empty series.");
            return;
        }

        Bar lastBar = series.getBar(series.getEndIndex());
        Instant lastInstant = lastBar.getEndTime();
        String baseName = buildBaseName(symbol, runLabel, "scalper_chart", lastInstant);
        Path outputFile = ArtifactRotation.resolveUniqueFile(outputDirectory, baseName, "csv", logger);

        List<Position> positions = record.getPositions();
        int barCount = series.getBarCount();
        int[] entriesPerBar = new int[barCount];
        int[] exitsPerBar = new int[barCount];
        Arrays.fill(entriesPerBar, 0);
        Arrays.fill(exitsPerBar, 0);

        for (Position position : positions) {
            if (!position.isClosed()) {
                continue;
            }
            int entryIndex = position.getEntry().getIndex();
            int exitIndex = position.getExit().getIndex();
            if (entryIndex >= 0 && entryIndex < barCount) {
                entriesPerBar[entryIndex] += 1;
            }
            if (exitIndex >= 0 && exitIndex < barCount) {
                exitsPerBar[exitIndex] += 1;
            }
        }

        double[] equityCurve = buildEquityCurve(series, positions);

        try (BufferedWriter writer = Files.newBufferedWriter(outputFile, StandardCharsets.UTF_8,
                StandardOpenOption.CREATE_NEW)) {
            writer.write(header());
            writer.newLine();

            for (int i = series.getBeginIndex(); i <= series.getEndIndex(); i++) {
                Bar bar = series.getBar(i);
                writer.write(formatLine(bar, entriesPerBar[i], exitsPerBar[i], equityCurve[i]));
                writer.newLine();
            }
        }

        logger.info(() -> "Exported chart dataset to " + outputFile.toAbsolutePath());
    }

    private static String buildBaseName(String symbol, String runLabel, String suffix, Instant timestamp) {
        StringBuilder builder = new StringBuilder(symbol.toLowerCase(Locale.ROOT));
        String sanitized = sanitizeLabel(runLabel);
        if (!sanitized.isEmpty()) {
            builder.append('_').append(sanitized);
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

    private static double[] buildEquityCurve(BarSeries series, List<Position> positions) {
        int barCount = series.getBarCount();
        double[] equity = new double[barCount];
        Arrays.fill(equity, Double.NaN);

        double currentEquity = 1.0;
        int positionIndex = 0;

        for (int i = series.getBeginIndex(); i <= series.getEndIndex(); i++) {
            equity[i] = currentEquity;

            while (positionIndex < positions.size()) {
                Position position = positions.get(positionIndex);
                if (!position.isClosed()) {
                    positionIndex++;
                    continue;
                }

                int exitIndex = position.getExit().getIndex();
                if (exitIndex > i) {
                    break;
                }

                Num grossReturn = position.getGrossReturn(series);
                currentEquity *= grossReturn.doubleValue();
                equity[i] = currentEquity;
                positionIndex++;
            }

            if (i > series.getBeginIndex() && Double.isNaN(equity[i])) {
                equity[i] = equity[i - 1];
            }
        }

        return equity;
    }

    private static String formatLine(Bar bar, int entrySignals, int exitSignals, double equity) {
        return String.format(Locale.US, "%s,%.8f,%.8f,%.8f,%.8f,%.4f,%d,%d,%.6f", bar.getEndTime(),
                bar.getOpenPrice().doubleValue(), bar.getHighPrice().doubleValue(), bar.getLowPrice().doubleValue(),
                bar.getClosePrice().doubleValue(), bar.getVolume().doubleValue(), entrySignals, exitSignals, equity);
    }

    private static String header() {
        return String.join(",", "timestamp_iso", "open", "high", "low", "close", "volume", "entry_signals",
                "exit_signals", "equity_curve");
    }
}
