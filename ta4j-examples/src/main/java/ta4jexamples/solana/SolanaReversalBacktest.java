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

import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseStrategy;
import org.ta4j.core.Indicator;
import org.ta4j.core.Strategy;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.indicators.ATRIndicator;
import org.ta4j.core.indicators.RSIIndicator;
import org.ta4j.core.indicators.averages.EMAIndicator;
import org.ta4j.core.indicators.averages.SMAIndicator;
import org.ta4j.core.indicators.candles.BearishEngulfingIndicator;
import org.ta4j.core.indicators.candles.BullishEngulfingIndicator;
import org.ta4j.core.indicators.candles.HammerIndicator;
import org.ta4j.core.indicators.helpers.ClosePriceIndicator;
import org.ta4j.core.indicators.helpers.ConstantIndicator;
import org.ta4j.core.indicators.helpers.VolumeIndicator;
import org.ta4j.core.indicators.numeric.NumericIndicator;
import org.ta4j.core.num.Num;
import org.ta4j.core.rules.BooleanIndicatorRule;
import org.ta4j.core.rules.CrossedDownIndicatorRule;
import org.ta4j.core.rules.CrossedUpIndicatorRule;
import org.ta4j.core.rules.OverIndicatorRule;
import org.ta4j.core.rules.StopGainRule;
import org.ta4j.core.rules.StopLossRule;
import org.ta4j.core.rules.TrailingStopLossRule;

import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.ZonedDateTime;
import java.util.Locale;
import java.util.Optional;
import java.util.logging.Level;
import java.util.logging.Logger;

import ta4jexamples.solana.SolanaBacktestSupport.DataSource;
import ta4jexamples.solana.SolanaBacktestSupport.LookbackWindow;
import ta4jexamples.solana.rules.LossCooldownRule;

/**
 * Backtests a candlestick reversal strategy for SOL/USDT using Binance market
 * data.
 */
public class SolanaReversalBacktest {

    private static final Logger LOGGER = Logger.getLogger(SolanaReversalBacktest.class.getName());

    public static void main(String[] args) {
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

        BarSeries series1m = SolanaBacktestSupport.loadSeries(dataSource, client, symbol, start, end, expectedBars,
                LOGGER, datasetPath);
        if (series1m.isEmpty()) {
            LOGGER.severe("Unable to obtain any bars; aborting backtest.");
            return;
        }
        LOGGER.info(() -> "Loaded " + series1m.getBarCount() + " one-minute bars from "
                + series1m.getSeriesPeriodDescription());

        Strategy strategy = buildStrategy(series1m);
        TradingRecord record = SolanaBacktestSupport.executeAndReport(series1m, strategy, LOGGER);

        Path exportDir = Paths.get("solana-datasets");
        try {
            SolanaBacktestSupport.exportPerformanceReport(symbol, dataSource, lookback.description(),
                    datasetPath.orElse(null), series1m, strategy, record, null, false, 0d, null, exportDir, "", LOGGER);
        } catch (IOException ex) {
            LOGGER.log(Level.SEVERE, "Failed to export performance report", ex);
        }
    }

    private static Strategy buildStrategy(BarSeries series) {
        var numFactory = series.numFactory();

        ClosePriceIndicator close = new ClosePriceIndicator(series);
        EMAIndicator emaFast = new EMAIndicator(close, 8);
        EMAIndicator emaSlow = new EMAIndicator(close, 21);
        SMAIndicator swingSma = new SMAIndicator(close, 50);

        RSIIndicator rsi = new RSIIndicator(close, 14);
        Indicator<Num> rsiRecoveryLevel = new ConstantIndicator<>(series, numFactory.numOf(45));
        Indicator<Num> rsiFadeLevel = new ConstantIndicator<>(series, numFactory.numOf(68));

        VolumeIndicator volume = new VolumeIndicator(series);
        SMAIndicator volumeSma = new SMAIndicator(volume, 34);
        NumericIndicator volumeNumeric = NumericIndicator.of(volume);
        NumericIndicator volumeSmaNumeric = NumericIndicator.of(volumeSma);

        ATRIndicator atr = new ATRIndicator(series, 14);
        NumericIndicator atrPercent = NumericIndicator.of(atr)
                .dividedBy(close)
                .multipliedBy(numFactory.hundred().doubleValue());
        Indicator<Num> atrFloor = new ConstantIndicator<>(series, numFactory.numOf(0.12));

        HammerIndicator hammer = new HammerIndicator(series, 2.5, 1.4);
        BullishEngulfingIndicator bullishEngulfing = new BullishEngulfingIndicator(series);
        BearishEngulfingIndicator bearishEngulfing = new BearishEngulfingIndicator(series);

        var patternRule = new BooleanIndicatorRule(hammer).or(new BooleanIndicatorRule(bullishEngulfing));

        var trendRule = new OverIndicatorRule(emaFast, emaSlow).and(new OverIndicatorRule(swingSma, emaSlow));

        var volumeRule = new OverIndicatorRule(volumeNumeric, volumeSmaNumeric.multipliedBy(1.25));
        var atrRule = new OverIndicatorRule(atrPercent, atrFloor);
        var emaSupportRule = new OverIndicatorRule(close, emaFast);
        var rsiRecoveryRule = new CrossedUpIndicatorRule(rsi, rsiRecoveryLevel);

        var confirmationRule = rsiRecoveryRule.and(volumeRule).and(atrRule).and(emaSupportRule);

        var entryRule = patternRule.and(trendRule).and(confirmationRule).and(new LossCooldownRule(18));

        double stopLossPercent = 0.18;
        double takeProfitPercent = 0.38;
        double trailPercent = 0.24;

        var stopLoss = new StopLossRule(close, stopLossPercent);
        var takeProfit = new StopGainRule(close, takeProfitPercent);
        var trailing = new TrailingStopLossRule(close, numFactory.numOf(trailPercent), 4);
        var rsiExit = new CrossedDownIndicatorRule(rsi, rsiFadeLevel);
        var emaFailure = new CrossedDownIndicatorRule(emaFast, emaSlow);
        var bearishPatternExit = new BooleanIndicatorRule(bearishEngulfing);

        var exitRule = stopLoss.or(takeProfit).or(trailing).or(rsiExit).or(emaFailure).or(bearishPatternExit);

        return new BaseStrategy("solana-reversal", entryRule, exitRule);
    }
}
