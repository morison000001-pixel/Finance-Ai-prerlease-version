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
import java.time.Duration;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.logging.Level;
import java.util.logging.Logger;

import java.net.Proxy;

/**
 * CLI helper that walks the Binance spot klines API month-by-month from a start
 * date to an end date (inclusive) exporting one-minute SOL/USDT bars to CSV.
 * Designed to squeeze the maximum 10-year lookback permitted with the
 * public/free endpoint.
 */
public final class BinanceKlinesExporter {

    private static final Logger LOGGER = Logger.getLogger(BinanceKlinesExporter.class.getName());
    private static final DateTimeFormatter ISO_INSTANT = DateTimeFormatter.ISO_INSTANT;
    private static final String DEFAULT_SYMBOL = "SOLUSDT";
    private static final Duration BASE_INTERVAL = Duration.ofMinutes(1);

    private BinanceKlinesExporter() {
    }

    public static void main(String[] args) {
        Locale.setDefault(Locale.US);
        CliOptions options = CliOptions.parse(args);
        Path outputPath;
        try {
            outputPath = ArtifactRotation.prepare(options.output(), LOGGER);
        } catch (IOException ex) {
            LOGGER.log(Level.SEVERE, "Unable to prepare output path", ex);
            return;
        }

        Path finalOutput = outputPath;
        LOGGER.info(() -> String.format(Locale.US, "Exporting %s klines from %s to %s into %s", options.symbol(),
                options.from(), options.to(), finalOutput.toAbsolutePath()));

        BinanceKlinesClient client = options.proxyConfig() == null ? new BinanceKlinesClient()
                : new BinanceKlinesClient(options.proxyConfig());
        if (options.proxyConfig() != null) {
            LOGGER.info(() -> String.format(Locale.US, "Routing requests through %s proxy %s:%d",
                    options.proxyConfig().type(), options.proxyConfig().host(), options.proxyConfig().port()));
        }
        ZonedDateTime cursor = options.from();
        ZonedDateTime end = options.to();
        int chunkIndex = 0;

        try {
            try (BufferedWriter writer = Files.newBufferedWriter(finalOutput)) {
                writer.write("timestamp,open,high,low,close,volume,trades\n");
                while (cursor.isBefore(end)) {
                    ZonedDateTime chunkEnd = cursor.plusDays(options.chunkDays());
                    if (chunkEnd.isAfter(end)) {
                        chunkEnd = end;
                    }
                    final ZonedDateTime requestStart = cursor;
                    final ZonedDateTime requestEnd = chunkEnd;
                    final int currentChunk = ++chunkIndex;
                    LOGGER.info(() -> String.format(Locale.US, "Fetching chunk %d: %s -> %s", currentChunk,
                            requestStart, requestEnd));
                    BarSeries chunk = client.loadSeries(options.symbol(), BinanceKlinesClient.Interval.MINUTE_1,
                            requestStart, requestEnd);
                    if (chunk.isEmpty()) {
                        LOGGER.warning("Received empty response; advancing cursor and continuing.");
                        cursor = requestEnd;
                        continue;
                    }
                    for (int i = chunk.getBeginIndex(); i <= chunk.getEndIndex(); i++) {
                        Bar bar = chunk.getBar(i);
                        writer.write(String.format(Locale.US, "%s,%s,%s,%s,%s,%s,%d\n",
                                ISO_INSTANT.format(bar.getEndTime()), bar.getOpenPrice(), bar.getHighPrice(),
                                bar.getLowPrice(), bar.getClosePrice(), bar.getVolume(), bar.getTrades()));
                    }
                    cursor = requestEnd;
                    try {
                        Thread.sleep(options.sleepMillis());
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        return;
                    }
                }
            }
            LOGGER.info(() -> String.format(Locale.US, "Export complete. Output written to %s",
                    finalOutput.toAbsolutePath()));
        } catch (IOException ex) {
            LOGGER.log(Level.SEVERE, "Failed to export Binance klines", ex);
        }
    }

    private record CliOptions(String symbol, ZonedDateTime from, ZonedDateTime to, Path output, int chunkDays,
            long sleepMillis, BinanceKlinesClient.ProxyConfig proxyConfig) {

        static CliOptions parse(String[] args) {
            String symbol = DEFAULT_SYMBOL;
            ZonedDateTime from = ZonedDateTime.of(LocalDate.of(2018, 1, 1).atStartOfDay(), ZoneOffset.UTC);
            ZonedDateTime to = ZonedDateTime.now(ZoneOffset.UTC);
            Path output = Paths.get("solana-datasets", "binance_solusdt_1m_full.csv");
            int chunkDays = 30;
            long sleepMillis = 200L;
            String proxyHost = null;
            int proxyPort = -1;
            Proxy.Type proxyType = Proxy.Type.HTTP;
            String proxyUser = null;
            String proxyPass = null;

            if (args != null) {
                for (String arg : args) {
                    if (arg == null || arg.isBlank()) {
                        continue;
                    }
                    String trimmed = arg.trim();
                    if (trimmed.startsWith("--symbol=")) {
                        symbol = trimmed.substring("--symbol=".length()).toUpperCase(Locale.ROOT);
                    } else if (trimmed.startsWith("--from=")) {
                        from = ZonedDateTime.parse(trimmed.substring("--from=".length()));
                    } else if (trimmed.startsWith("--to=")) {
                        to = ZonedDateTime.parse(trimmed.substring("--to=".length()));
                    } else if (trimmed.startsWith("--output=")) {
                        output = Paths.get(trimmed.substring("--output=".length()));
                    } else if (trimmed.startsWith("--chunk-days=")) {
                        chunkDays = Integer.parseInt(trimmed.substring("--chunk-days=".length()));
                    } else if (trimmed.startsWith("--sleep-ms=")) {
                        sleepMillis = Long.parseLong(trimmed.substring("--sleep-ms=".length()));
                    } else if (trimmed.startsWith("--proxy-host=")) {
                        proxyHost = trimmed.substring("--proxy-host=".length());
                    } else if (trimmed.startsWith("--proxy-port=")) {
                        proxyPort = Integer.parseInt(trimmed.substring("--proxy-port=".length()));
                    } else if (trimmed.startsWith("--proxy-type=")) {
                        String type = trimmed.substring("--proxy-type=".length()).trim().toUpperCase(Locale.ROOT);
                        proxyType = switch (type) {
                        case "HTTP" -> Proxy.Type.HTTP;
                        case "SOCKS", "SOCKS5", "SOCKS4" -> Proxy.Type.SOCKS;
                        default -> throw new IllegalArgumentException("Unsupported proxy type: " + type);
                        };
                    } else if (trimmed.startsWith("--proxy-user=")) {
                        proxyUser = trimmed.substring("--proxy-user=".length());
                    } else if (trimmed.startsWith("--proxy-pass=")) {
                        proxyPass = trimmed.substring("--proxy-pass=".length());
                    }
                }
            }
            if (chunkDays <= 0) {
                chunkDays = 1;
            }
            if (sleepMillis < 0) {
                sleepMillis = 0;
            }
            BinanceKlinesClient.ProxyConfig proxyConfig = null;
            if (proxyHost != null) {
                if (proxyPort <= 0) {
                    throw new IllegalArgumentException("--proxy-port must be provided when --proxy-host is set");
                }
                proxyConfig = new BinanceKlinesClient.ProxyConfig(proxyType, proxyHost.trim(), proxyPort, proxyUser,
                        proxyPass);
            }
            return new CliOptions(symbol, from, to, output, chunkDays, sleepMillis, proxyConfig);
        }
    }
}
