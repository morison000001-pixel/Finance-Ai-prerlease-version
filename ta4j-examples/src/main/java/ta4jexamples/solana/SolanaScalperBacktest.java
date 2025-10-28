package ta4jexamples.solana;

import org.ta4j.core.Bar;
import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBarSeriesBuilder;
import org.ta4j.core.Strategy;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.num.Num;
import org.ta4j.core.utils.BarSeriesUtils;
import ta4jexamples.solana.SolanaBacktestSupport.DataSource;
import ta4jexamples.solana.SolanaBacktestSupport.LookbackWindow;
import ta4jexamples.solana.ml.MlTradeFilter;
import ta4jexamples.solana.ml.XGBoostMlTradeFilter;

import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Duration;
import java.time.ZonedDateTime;
import java.util.Locale;
import java.util.Optional;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * Backtests the multi-timeframe VWAP scalper on SOL/USDT using Binance market data.
 */
public class SolanaScalperBacktest {

    private static final Logger LOGGER = Logger.getLogger(SolanaScalperBacktest.class.getName());

    public static void main(String[] args) {
                LOGGER.info(() -> "CLI args: " + java.util.Arrays.toString(args));
                Locale.setDefault(Locale.US);

                DataSource dataSource = SolanaBacktestSupport.resolveDataSource(args);
                LOGGER.info(() -> "Using data source: " + dataSource);

                String symbol = SolanaBacktestSupport.resolveSymbol(args, LOGGER);
                LOGGER.info(() -> "Resolved symbol: " + symbol);

                LookbackWindow lookback = SolanaBacktestSupport.resolveLookback(args, LOGGER);
                LOGGER.info(() -> "Requested lookback: " + lookback.description());

                var client = new BinanceKlinesClient();
                Optional<ZonedDateTime> endOverride = SolanaBacktestSupport.resolveEndTime(args, LOGGER);
                ZonedDateTime end = endOverride.orElseGet(SolanaBacktestSupport::defaultEndTime);
                endOverride.ifPresent(customEnd -> LOGGER.info(() -> "Custom end time: " + customEnd));
                ZonedDateTime start = end.minus(lookback.amount());
                long minuteSpan = SolanaBacktestSupport.computeMinuteSpan(start, end);
                int expectedBars = (int) Math.min(Integer.MAX_VALUE, minuteSpan);

                Optional<Path> datasetPath = SolanaBacktestSupport.resolveDatasetPath(args, LOGGER, symbol,
                        BinanceKlinesClient.Interval.MINUTE_1);
                datasetPath.ifPresent(path -> LOGGER.info(() -> "Using CSV dataset: " + path));

                BarSeries series1m = SolanaBacktestSupport.loadSeries(dataSource, client, symbol, start, end, expectedBars, LOGGER, datasetPath);
                if (series1m.isEmpty()) {
                        LOGGER.severe("Unable to obtain any bars; aborting backtest.");
                        return;
                }
        LOGGER.info("Base series num factory: " + series1m.numFactory().getClass().getSimpleName());
        LOGGER.info(() -> "Loaded " + series1m.getBarCount() + " one-minute bars from "
                + series1m.getSeriesPeriodDescription());

        BarSeries series5m = BarSeriesUtils.aggregateBars(series1m, Duration.ofMinutes(5), symbol + "-5m");
        BarSeries series15m = BarSeriesUtils.aggregateBars(series1m, Duration.ofMinutes(15), symbol + "-15m");
        BarSeries series60m = BarSeriesUtils.aggregateBars(series1m, Duration.ofHours(1), symbol + "-60m");
        if (!series5m.numFactory().getClass().equals(series1m.numFactory().getClass())) {
                series5m = BarSeriesUtils.convertBarSeries(series5m, series1m.numFactory());
        }
        if (!series15m.numFactory().getClass().equals(series1m.numFactory().getClass())) {
                series15m = BarSeriesUtils.convertBarSeries(series15m, series1m.numFactory());
        }
        if (!series60m.numFactory().getClass().equals(series1m.numFactory().getClass())) {
                series60m = BarSeriesUtils.convertBarSeries(series60m, series1m.numFactory());
        }
        LOGGER.info("60m series num factory: " + series60m.numFactory().getClass().getSimpleName());
        BarSeries heikinSeries60m = buildHeikinAshiSeries(series60m);

                var context = SolanaStrategyFactory.buildContext(series1m, series5m, series15m, heikinSeries60m);
                Path modelPath = SolanaBacktestSupport.resolveModelPath(args, LOGGER).orElse(null);
                double mlThreshold = SolanaBacktestSupport.resolveMlThreshold(args, LOGGER, 0.55);
                Optional<String> runLabelOpt = SolanaBacktestSupport.resolveRunLabel(args, LOGGER);
                runLabelOpt.ifPresent(value -> LOGGER.info(() -> "Run label: " + value));
                String runLabel = runLabelOpt.orElse("");

                        try (MlTradeFilter mlFilter = XGBoostMlTradeFilter.load(modelPath, LOGGER)) {
                                if (mlFilter.isReady()) {
                                        LOGGER.info(() -> String.format(Locale.US,
                                                        "ML filter active (threshold %.2f) using model %s",
                                                        mlThreshold,
                                                        modelPath != null ? modelPath.toAbsolutePath() : "<inline>"));
                                } else {
                                        LOGGER.info("Proceeding without ML filter (rules-only mode).");
                                }
                        Strategy strategy = SolanaStrategyFactory.buildScalperStrategy(context, mlFilter, mlThreshold);
                        TradingRecord record = SolanaBacktestSupport.executeAndReport(series1m, strategy, LOGGER, context.telemetry());

                        Path exportDir = Paths.get("solana-datasets");
                        try {
                                SolanaBacktestSupport.exportPerformanceReport(
                                        symbol,
                                        dataSource,
                                        lookback.description(),
                                        datasetPath.orElse(null),
                                        series1m,
                                        strategy,
                                        record,
                                        context.telemetry(),
                                        mlFilter.isReady(),
                                        mlThreshold,
                                        modelPath,
                                        exportDir,
                                        runLabel,
                                        LOGGER);
                        } catch (IOException e) {
                                LOGGER.log(Level.SEVERE, "Failed to export performance report", e);
                        }
                        try {
                                SolanaFeatureLogger.exportTradeDataset(symbol, context, record, exportDir, runLabel, LOGGER);
                        } catch (IOException e) {
                                LOGGER.log(Level.SEVERE, "Failed to export feature dataset", e);
                        }

                        try {
                                SolanaChartExporter.exportSeriesWithSignals(symbol, series1m, record, exportDir, runLabel, LOGGER);
                        } catch (IOException e) {
                                LOGGER.log(Level.SEVERE, "Failed to export chart dataset", e);
                        }
                } catch (Exception e) {
                        LOGGER.log(Level.SEVERE, "Unexpected ML filter failure", e);
                }
    }

    private static BarSeries buildHeikinAshiSeries(BarSeries input) {
        var haSeries = new BaseBarSeriesBuilder().withName(input.getName() + "-HA")
                .withNumFactory(input.numFactory())
                .build();
        var numFactory = input.numFactory();
        var builder = new org.ta4j.core.bars.HeikinAshiBarBuilder(numFactory);
        Num prevOpen = null;
        Num prevClose = null;

        for (int i = input.getBeginIndex(); i <= input.getEndIndex(); i++) {
            Bar bar = input.getBar(i);
            builder.timePeriod(bar.getTimePeriod())
                    .beginTime(bar.getBeginTime())
                    .endTime(bar.getEndTime())
                    .openPrice(bar.getOpenPrice())
                    .highPrice(bar.getHighPrice())
                    .lowPrice(bar.getLowPrice())
                    .closePrice(bar.getClosePrice())
                    .volume(bar.getVolume())
                    .amount(bar.getAmount())
                    .trades(bar.getTrades());
            if (prevOpen != null && prevClose != null) {
                builder.previousHeikinAshiOpenPrice(prevOpen)
                        .previousHeikinAshiClosePrice(prevClose);
            }
            Bar haBar = builder.build();
            haSeries.addBar(haBar);
            prevOpen = haBar.getOpenPrice();
            prevClose = haBar.getClosePrice();
        }
        return haSeries;
    }
}
