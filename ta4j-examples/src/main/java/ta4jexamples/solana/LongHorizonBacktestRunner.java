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

import java.nio.file.Files;
import java.time.YearMonth;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * Convenience entry-point that sweeps long-horizon windows using the scalper
 * backtest. Each window reuses a pre-downloaded CSV dataset so we can validate
 * strategy performance across multi-year periods without re-fetching data.
 */
public final class LongHorizonBacktestRunner {

    private static final Logger LOGGER = Logger.getLogger(LongHorizonBacktestRunner.class.getName());

    private LongHorizonBacktestRunner() {
    }

    public static void main(String[] args) {
        CliOptions options = CliOptions.parse(args);
        if (!Files.exists(options.dataset())) {
            LOGGER.severe(() -> "Dataset file not found: " + options.dataset());
            return;
        }
        List<BacktestWindow> windows = buildWindows(options);
        LOGGER.info(() -> String.format(Locale.US, "Running %d windows (%d months each)", windows.size(),
                options.windowMonths()));
        for (BacktestWindow window : windows) {
            runWindow(window, options);
        }
    }

    private static void runWindow(BacktestWindow window, CliOptions options) {
        YearMonth endMonth = window.end();
        YearMonth startMonth = window.start();
        ZonedDateTime end = endMonth.plusMonths(1).atDay(1).atStartOfDay(ZoneOffset.UTC);
        String rangeArg = options.windowMonths() + "m";
        String runLabel = String.format(Locale.US, "%s_%s", startMonth, endMonth);
        String[] backtestArgs = new String[] { "--symbol=" + options.symbol(), "--range=" + rangeArg, "--end=" + end,
                "--dataset=" + options.dataset().toString(), "--run-label=" + runLabel };
        LOGGER.info(() -> String.format(Locale.US, "Window %s -> %s", startMonth, endMonth));
        try {
            SolanaScalperBacktest.main(backtestArgs);
        } catch (Exception ex) {
            LOGGER.log(Level.SEVERE, "Backtest failed for window " + runLabel, ex);
        }
    }

    private static List<BacktestWindow> buildWindows(CliOptions options) {
        List<BacktestWindow> windows = new ArrayList<>();
        YearMonth cursor = options.from();
        while (!cursor.plusMonths(options.windowMonths() - 1L).isAfter(options.to())) {
            YearMonth end = cursor.plusMonths(options.windowMonths() - 1L);
            windows.add(new BacktestWindow(cursor, end));
            cursor = cursor.plusMonths(options.stepMonths());
        }
        return windows;
    }

    private record BacktestWindow(YearMonth start, YearMonth end) {
    }

    private record CliOptions(String symbol, java.nio.file.Path dataset, YearMonth from, YearMonth to, int windowMonths,
            int stepMonths) {

        static CliOptions parse(String[] args) {
            String symbol = "SOLUSDT";
            java.nio.file.Path dataset = java.nio.file.Paths
                    .get("solana-datasets", "binance_archives", "SOLUSDT", "1m", "SOLUSDT-1m-2018-01_to_2025-12.csv")
                    .toAbsolutePath();
            YearMonth from = YearMonth.of(2018, 1);
            YearMonth to = YearMonth.now();
            int windowMonths = 24;
            int stepMonths = 12;

            if (args != null) {
                for (String raw : args) {
                    if (raw == null || raw.isBlank()) {
                        continue;
                    }
                    String trimmed = raw.trim();
                    if (trimmed.startsWith("--symbol=")) {
                        symbol = trimmed.substring("--symbol=".length()).toUpperCase(Locale.ROOT);
                    } else if (trimmed.startsWith("--dataset=")) {
                        dataset = java.nio.file.Paths.get(trimmed.substring("--dataset=".length()))
                                .toAbsolutePath()
                                .normalize();
                    } else if (trimmed.startsWith("--from=")) {
                        from = parseYearMonth(trimmed.substring("--from=".length()), from);
                    } else if (trimmed.startsWith("--to=")) {
                        to = parseYearMonth(trimmed.substring("--to=".length()), to);
                    } else if (trimmed.startsWith("--window-months=")) {
                        windowMonths = parsePositiveInt(trimmed.substring("--window-months=".length()), windowMonths,
                                "window-months");
                    } else if (trimmed.startsWith("--step-months=")) {
                        stepMonths = parsePositiveInt(trimmed.substring("--step-months=".length()), stepMonths,
                                "step-months");
                    }
                }
            }

            if (to.isBefore(from)) {
                YearMonth tmp = from;
                from = to;
                to = tmp;
            }
            if (stepMonths <= 0) {
                stepMonths = windowMonths;
            }
            return new CliOptions(symbol, dataset, from, to, windowMonths, stepMonths);
        }

        private static YearMonth parseYearMonth(String value, YearMonth fallback) {
            if (value == null || value.isBlank()) {
                return fallback;
            }
            try {
                return YearMonth.parse(value);
            } catch (Exception ex) {
                Logger.getLogger(LongHorizonBacktestRunner.class.getName())
                        .warning(() -> "Unable to parse year-month: " + value);
                return fallback;
            }
        }

        private static int parsePositiveInt(String value, int fallback, String optionName) {
            try {
                int parsed = Integer.parseInt(value);
                if (parsed <= 0) {
                    Logger.getLogger(LongHorizonBacktestRunner.class.getName())
                            .warning(() -> optionName + " must be positive; using " + fallback);
                    return fallback;
                }
                return parsed;
            } catch (NumberFormatException ex) {
                Logger.getLogger(LongHorizonBacktestRunner.class.getName())
                        .warning(() -> "Unable to parse integer for " + optionName + ": " + value);
                return fallback;
            }
        }
    }
}
