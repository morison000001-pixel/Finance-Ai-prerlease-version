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

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Optional;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * Convenience entry-point to download the maximum Alpha Vantage daily history
 * for a crypto pair and dump it to CSV for further analysis.
 */
public final class AlphaVantageDailyExporter {

    private static final Logger LOGGER = Logger.getLogger(AlphaVantageDailyExporter.class.getName());
    private static final DateTimeFormatter ISO_INSTANT = DateTimeFormatter.ISO_OFFSET_DATE_TIME;
    private static final String DEFAULT_SYMBOL = "SOL";
    private static final String DEFAULT_MARKET = "USD";

    private AlphaVantageDailyExporter() {
    }

    public static void main(String[] args) {
        Locale.setDefault(Locale.US);
        CliOptions options = CliOptions.parse(args);

        String apiKey = options.apiKey().orElseGet(() -> System.getenv("ALPHAVANTAGE_API_KEY"));
        if (apiKey == null || apiKey.isBlank()) {
            LOGGER.severe("Alpha Vantage API key missing. Provide --api-key=YOUR_KEY or set ALPHAVANTAGE_API_KEY.");
            return;
        }

        AlphaVantageCryptoClient client = new AlphaVantageCryptoClient();
        try {
            BarSeries series = client.loadDailySeries(options.symbol(), options.market(), apiKey);
            if (series.isEmpty()) {
                LOGGER.warning("Alpha Vantage returned no data. Check symbol/market and API key limits.");
                return;
            }
            Path output;
            try {
                output = ArtifactRotation.prepare(options.output(), LOGGER);
            } catch (IOException rotationEx) {
                LOGGER.log(Level.SEVERE, "Unable to prepare Alpha Vantage output path", rotationEx);
                return;
            }
            exportSeries(series, output);
            Bar first = series.getBar(series.getBeginIndex());
            Bar last = series.getBar(series.getEndIndex());
            LOGGER.info(() -> String.format(Locale.US, "Exported %d daily bars (%s -> %s) to %s", series.getBarCount(),
                    ISO_INSTANT.format(first.getBeginTime()), ISO_INSTANT.format(last.getEndTime()),
                    output.toAbsolutePath()));
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            LOGGER.log(Level.SEVERE, "Interrupted while downloading Alpha Vantage history", ex);
        } catch (IOException ex) {
            LOGGER.log(Level.SEVERE, "Failed to download Alpha Vantage daily history", ex);
        }
    }

    private static void exportSeries(BarSeries series, Path output) throws IOException {
        try (BufferedWriter writer = Files.newBufferedWriter(output)) {
            writer.write("timestamp,open,high,low,close,volume,amount\n");
            for (int i = series.getBeginIndex(); i <= series.getEndIndex(); i++) {
                Bar bar = series.getBar(i);
                writer.write(String.format(Locale.US, "%s,%s,%s,%s,%s,%s,%s\n", ISO_INSTANT.format(bar.getEndTime()),
                        bar.getOpenPrice(), bar.getHighPrice(), bar.getLowPrice(), bar.getClosePrice(), bar.getVolume(),
                        bar.getAmount()));
            }
        }
    }

    private record CliOptions(String symbol, String market, Path output, Optional<String> apiKey) {

        static CliOptions parse(String[] args) {
            String symbol = DEFAULT_SYMBOL;
            String market = DEFAULT_MARKET;
            Path output = Paths.get("solana-datasets", String.format("alphavantage_%s%s_daily.csv",
                    symbol.toLowerCase(Locale.ROOT), market.toLowerCase(Locale.ROOT)));
            Optional<String> apiKey = Optional.empty();

            if (args != null) {
                for (String arg : args) {
                    if (arg == null || arg.isBlank()) {
                        continue;
                    }
                    String trimmed = arg.trim();
                    if (trimmed.startsWith("--symbol=")) {
                        symbol = trimmed.substring("--symbol=".length()).toUpperCase(Locale.ROOT);
                    } else if (trimmed.startsWith("--market=")) {
                        market = trimmed.substring("--market=".length()).toUpperCase(Locale.ROOT);
                    } else if (trimmed.startsWith("--output=")) {
                        output = Paths.get(trimmed.substring("--output=".length()));
                    } else if (trimmed.startsWith("--api-key=")) {
                        apiKey = Optional.ofNullable(trimmed.substring("--api-key=".length()).trim())
                                .filter(s -> !s.isEmpty());
                    }
                }
            }

            // Adjust default output if symbol/market changed after parsing options.
            if (!output.isAbsolute() && output.toString().contains("alphavantage_")) {
                output = Paths.get("solana-datasets", String.format("alphavantage_%s%s_daily.csv",
                        symbol.toLowerCase(Locale.ROOT), market.toLowerCase(Locale.ROOT)));
            }

            return new CliOptions(symbol, market, output, apiKey);
        }
    }
}
