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

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Duration;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.Optional;
import java.util.stream.Collectors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * Downloads Binance monthly klines archives (data.binance.vision) and unpacks
 * them into a normalized directory structure. Optionally merges the resulting
 * CSVs into a single long-horizon dataset suitable for backtesting.
 */
public final class BinanceMonthlyArchiveDownloader {

    private static final Logger LOGGER = Logger.getLogger(BinanceMonthlyArchiveDownloader.class.getName());
    private static final String BASE_URL = "https://data.binance.vision/data/spot/monthly/klines";

    private BinanceMonthlyArchiveDownloader() {
    }

    public static void main(String[] args) {
        CliOptions options = CliOptions.parse(args);
        HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).build();

        try {
            downloadRange(client, options);
            if (options.mergeArchives()) {
                mergeMonthlyCsvs(options);
            }
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            LOGGER.log(Level.SEVERE, "Download interrupted", ex);
        } catch (IOException ex) {
            LOGGER.log(Level.SEVERE, "Failed to download Binance monthly archives", ex);
        }
    }

    private static void downloadRange(HttpClient client, CliOptions options) throws IOException, InterruptedException {
        YearMonth cursor = options.from();
        while (!cursor.isAfter(options.to())) {
            downloadMonth(client, options, cursor);
            cursor = cursor.plusMonths(1);
        }
    }

    private static void downloadMonth(HttpClient client, CliOptions options, YearMonth month)
            throws IOException, InterruptedException {
        Path monthDir = resolveMonthDirectory(options.output(), options.symbol(), options.interval(), month);
        Files.createDirectories(monthDir);
        String fileStem = buildFileStem(options.symbol(), options.interval(), month);
        Path csvPath = monthDir.resolve(fileStem + ".csv");
        if (Files.exists(csvPath) && !options.force()) {
            LOGGER.info(() -> String.format(Locale.US, "Skipping %s (%s) – CSV already present", month,
                    csvPath.toAbsolutePath()));
            return;
        }

        URI uri = buildArchiveUri(options.symbol(), options.interval(), month);
        LOGGER.info(() -> String.format(Locale.US, "Downloading %s", uri));
        HttpRequest request = HttpRequest.newBuilder(uri).timeout(Duration.ofMinutes(2)).GET().build();
        HttpResponse<InputStream> response = client.send(request, HttpResponse.BodyHandlers.ofInputStream());
        if (response.statusCode() == 404) {
            LOGGER.warning(() -> String.format(Locale.US, "Archive missing for %s", uri));
            return;
        }
        if (response.statusCode() != 200) {
            LOGGER.warning(
                    () -> String.format(Locale.US, "Unexpected status %d downloading %s", response.statusCode(), uri));
            return;
        }

        unpackZip(response.body(), csvPath, options.force());
        LOGGER.info(() -> String.format(Locale.US, "Saved %s", csvPath.toAbsolutePath()));
    }

    private static void unpackZip(InputStream zipStream, Path csvPath, boolean force) throws IOException {
        try (ZipInputStream zis = new ZipInputStream(zipStream)) {
            ZipEntry entry;
            boolean extracted = false;
            while ((entry = zis.getNextEntry()) != null) {
                if (entry.isDirectory()) {
                    zis.closeEntry();
                    continue;
                }
                Path normalized = csvPath.getParent().resolve(entry.getName()).normalize();
                if (!normalized.startsWith(csvPath.getParent())) {
                    throw new IOException("Zip entry escapes target directory: " + entry.getName());
                }
                Path target = csvPath.getParent().resolve(csvPath.getFileName());
                if (Files.exists(target) && !force) {
                    LOGGER.fine(() -> String.format(Locale.US, "Target %s exists; skipping overwrite", target));
                    return;
                }
                try (OutputStream output = Files.newOutputStream(target)) {
                    zis.transferTo(output);
                }
                extracted = true;
                zis.closeEntry();
                break;
            }
            if (!extracted) {
                throw new IOException("No file entries found in archive");
            }
        }
    }

    private static void mergeMonthlyCsvs(CliOptions options) throws IOException {
        Path intervalDir = resolveIntervalDirectory(options.output(), options.symbol(), options.interval());
        if (!Files.exists(intervalDir)) {
            LOGGER.warning(() -> "Interval directory missing; nothing to merge: " + intervalDir.toAbsolutePath());
            return;
        }

        List<Path> csvFiles;
        try (var stream = Files.walk(intervalDir)) {
            csvFiles = stream
                    .filter(path -> Files.isRegularFile(path)
                            && path.getFileName().toString().toLowerCase(Locale.ROOT).endsWith(".csv"))
                    .sorted(Comparator.comparing(
                            path -> extractYearMonth(path.getFileName().toString()).orElse(YearMonth.of(1970, 1))))
                    .collect(Collectors.toCollection(ArrayList::new));
        }

        if (csvFiles.isEmpty()) {
            LOGGER.warning(() -> "No CSV files found to merge in " + intervalDir.toAbsolutePath());
            return;
        }

        Path mergedPath = intervalDir
                .resolve(buildMergedFilename(options.symbol(), options.interval(), options.from(), options.to()));
        LOGGER.info(() -> String.format(Locale.US, "Merging %d monthly CSVs into %s", csvFiles.size(),
                mergedPath.toAbsolutePath()));
        boolean headerWritten = false;
        try (BufferedWriter writer = Files.newBufferedWriter(mergedPath, StandardCharsets.UTF_8)) {
            for (Path csv : csvFiles) {
                try (BufferedReader reader = Files.newBufferedReader(csv, StandardCharsets.UTF_8)) {
                    String header = reader.readLine();
                    if (header == null) {
                        LOGGER.warning(() -> "Empty CSV encountered: " + csv.toAbsolutePath());
                        continue;
                    }
                    if (!headerWritten) {
                        writer.write(header);
                        writer.newLine();
                        headerWritten = true;
                    }
                    String line;
                    while ((line = reader.readLine()) != null) {
                        if (!line.trim().isEmpty()) {
                            writer.write(line);
                            writer.newLine();
                        }
                    }
                }
            }
        }
        LOGGER.info(() -> "Merged dataset ready at " + mergedPath.toAbsolutePath());
    }

    private static Path resolveMonthDirectory(Path output, String symbol, BinanceKlinesClient.Interval interval,
            YearMonth month) {
        return resolveIntervalDirectory(output, symbol, interval)
                .resolve(String.format(Locale.US, "%04d", month.getYear()))
                .resolve(String.format(Locale.US, "%02d", month.getMonthValue()));
    }

    private static Path resolveIntervalDirectory(Path output, String symbol, BinanceKlinesClient.Interval interval) {
        return output.resolve(symbol.toUpperCase(Locale.ROOT)).resolve(interval.getCode());
    }

    private static String buildFileStem(String symbol, BinanceKlinesClient.Interval interval, YearMonth month) {
        return String.format(Locale.US, "%s-%s-%04d-%02d", symbol.toUpperCase(Locale.ROOT), interval.getCode(),
                month.getYear(), month.getMonthValue());
    }

    private static String buildMergedFilename(String symbol, BinanceKlinesClient.Interval interval, YearMonth from,
            YearMonth to) {
        return String.format(Locale.US, "%s-%s-%s_to_%s.csv", symbol.toUpperCase(Locale.ROOT), interval.getCode(), from,
                to);
    }

    private static URI buildArchiveUri(String symbol, BinanceKlinesClient.Interval interval, YearMonth month) {
        String path = String.format(Locale.US, "%s/%s/%s/%s-%s-%04d-%02d.zip", BASE_URL,
                symbol.toUpperCase(Locale.ROOT), interval.getCode(), symbol.toUpperCase(Locale.ROOT),
                interval.getCode(), month.getYear(), month.getMonthValue());
        return URI.create(path);
    }

    private static Optional<YearMonth> extractYearMonth(String filename) {
        String sanitized = filename.replace(".csv", "");
        String[] tokens = sanitized.split("-");
        if (tokens.length < 4) {
            return Optional.empty();
        }
        try {
            int year = Integer.parseInt(tokens[tokens.length - 2]);
            int month = Integer.parseInt(tokens[tokens.length - 1]);
            return Optional.of(YearMonth.of(year, month));
        } catch (NumberFormatException ex) {
            return Optional.empty();
        }
    }

    private record CliOptions(String symbol, BinanceKlinesClient.Interval interval, YearMonth from, YearMonth to,
            Path output, boolean mergeArchives, boolean force) {

        static CliOptions parse(String[] args) {
            String symbol = "SOLUSDT";
            BinanceKlinesClient.Interval interval = BinanceKlinesClient.Interval.MINUTE_1;
            YearMonth from = YearMonth.now().minusYears(2);
            YearMonth to = YearMonth.now();
            Path output = Paths.get("solana-datasets", "binance_archives");
            boolean merge = true;
            boolean force = false;

            if (args != null) {
                for (String raw : args) {
                    if (raw == null || raw.isBlank()) {
                        continue;
                    }
                    String trimmed = raw.trim();
                    if (trimmed.startsWith("--symbol=")) {
                        symbol = trimmed.substring("--symbol=".length()).toUpperCase(Locale.ROOT);
                    } else if (trimmed.startsWith("--interval=")) {
                        interval = parseInterval(trimmed.substring("--interval=".length()), interval);
                    } else if (trimmed.startsWith("--from=")) {
                        from = parseYearMonth(trimmed.substring("--from=".length()), from);
                    } else if (trimmed.startsWith("--to=")) {
                        to = parseYearMonth(trimmed.substring("--to=".length()), to);
                    } else if (trimmed.startsWith("--output=")) {
                        output = Paths.get(trimmed.substring("--output=".length()));
                    } else if (Objects.equals(trimmed, "--no-merge")) {
                        merge = false;
                    } else if (Objects.equals(trimmed, "--force")) {
                        force = true;
                    }
                }
            }

            if (to.isBefore(from)) {
                YearMonth tmp = from;
                from = to;
                to = tmp;
            }

            return new CliOptions(symbol, interval, from, to, output.toAbsolutePath().normalize(), merge, force);
        }

        private static YearMonth parseYearMonth(String value, YearMonth fallback) {
            if (value == null || value.isBlank()) {
                return fallback;
            }
            try {
                return YearMonth.parse(value);
            } catch (Exception ex) {
                LOGGER.warning(() -> "Unable to parse year-month: " + value);
                return fallback;
            }
        }

        private static BinanceKlinesClient.Interval parseInterval(String code, BinanceKlinesClient.Interval fallback) {
            if (code == null || code.isBlank()) {
                return fallback;
            }
            String normalized = code.trim().toLowerCase(Locale.ROOT);
            for (BinanceKlinesClient.Interval candidate : BinanceKlinesClient.Interval.values()) {
                if (Objects.equals(candidate.getCode().toLowerCase(Locale.ROOT), normalized)) {
                    return candidate;
                }
            }
            LOGGER.warning(() -> "Unsupported interval code: " + code + "; falling back to " + fallback.getCode());
            return fallback;
        }
    }
}
