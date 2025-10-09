package ta4jexamples.solana;

import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseStrategy;
import org.ta4j.core.Indicator;
import org.ta4j.core.Rule;
import org.ta4j.core.Strategy;
import org.ta4j.core.indicators.ATRIndicator;
import org.ta4j.core.Trade;
import org.ta4j.core.indicators.RSIIndicator;
import org.ta4j.core.indicators.averages.EMAIndicator;
import org.ta4j.core.indicators.averages.SMAIndicator;
import org.ta4j.core.indicators.helpers.ClosePriceIndicator;
import org.ta4j.core.indicators.helpers.ConstantIndicator;
import org.ta4j.core.indicators.helpers.OpenPriceIndicator;
import org.ta4j.core.indicators.helpers.VolumeIndicator;
import org.ta4j.core.indicators.numeric.NumericIndicator;
import org.ta4j.core.indicators.volume.VWAPIndicator;
import org.ta4j.core.num.Num;
import org.ta4j.core.num.NumFactory;
import org.ta4j.core.rules.AndRule;
import org.ta4j.core.rules.CrossedDownIndicatorRule;
import org.ta4j.core.rules.CrossedUpIndicatorRule;
import org.ta4j.core.rules.OpenedPositionMinimumBarCountRule;
import org.ta4j.core.rules.OverIndicatorRule;
import org.ta4j.core.rules.StopGainRule;
import org.ta4j.core.rules.StopLossRule;
import org.ta4j.core.rules.TrailingStopLossRule;
import org.ta4j.core.rules.UnderIndicatorRule;
import ta4jexamples.solana.rules.LossCooldownRule;
import ta4jexamples.solana.rules.MlApprovalRule;
import ta4jexamples.solana.ml.MlTelemetry;
import ta4jexamples.solana.ml.MlTradeFilter;

import java.util.Objects;

/**
 * Builds the base Solana scalper strategy and exposes indicator context so the
 * ML feature pipeline can reuse identical calculations.
 */
public final class SolanaStrategyFactory {

    private SolanaStrategyFactory() {
    }

    public static SolanaScalperContext buildContext(BarSeries baseSeries,
                                                     BarSeries series5m,
                                                     BarSeries series15m,
                                                     BarSeries heikinSeries60m) {
        Objects.requireNonNull(baseSeries, "baseSeries");
        Objects.requireNonNull(series5m, "series5m");
        Objects.requireNonNull(series15m, "series15m");
        Objects.requireNonNull(heikinSeries60m, "heikinSeries60m");

        var numFactory = baseSeries.numFactory();

        final int emaFastLen = 9;
        final int emaSlowLen = 21;
        final int rsiLen = 14;
        final int volumeLookback = 20;
        final int emaTrendFastLen = 50;
        final int emaTrendSlowLen = 200;
        final int emaImpulseFastLen = 21;
        final int emaImpulseSlowLen = 34;
        final int atrLen = 14;
        final double minAtrPercent = 0.18;
        final double stopLossPercent = 0.28;
        final double takeProfitPercent = 0.45;
        final double trailPercent = 0.22;
        final double trailActivationPercent = 0.25;
        final double rsiBuyLevel = 45;
        final double rsiSellLevel = 65;

        ClosePriceIndicator close = new ClosePriceIndicator(baseSeries);
        EMAIndicator emaFast1m = new EMAIndicator(close, emaFastLen);
        EMAIndicator emaSlow1m = new EMAIndicator(close, emaSlowLen);
        RSIIndicator rsi = new RSIIndicator(close, rsiLen);

        VWAPIndicator vwap = new VWAPIndicator(baseSeries, Math.min(390, baseSeries.getBarCount()));
        NumericIndicator vwapNumeric = NumericIndicator.of(vwap);
        NumericIndicator upperBand = vwapNumeric.multipliedBy(1.0005);
        NumericIndicator lowerBand = vwapNumeric.multipliedBy(0.9995);

        VolumeIndicator volumeIndicator = new VolumeIndicator(baseSeries);
        SMAIndicator volumeSma = new SMAIndicator(volumeIndicator, volumeLookback);
        NumericIndicator volumeNumeric = NumericIndicator.of(volumeIndicator);
        NumericIndicator volumeSmaNumeric = NumericIndicator.of(volumeSma);
        NumericIndicator volumeThreshold = volumeSmaNumeric.multipliedBy(1.2);

        ATRIndicator atr = new ATRIndicator(baseSeries, atrLen);
        NumericIndicator atrPercent = NumericIndicator.of(atr)
                .dividedBy(close)
                .multipliedBy(numFactory.hundred().doubleValue());
        var atrThreshold = new ConstantIndicator<>(baseSeries, numFactory.numOf(minAtrPercent));

        EMAIndicator emaTrendFast = new EMAIndicator(new ClosePriceIndicator(series15m), emaTrendFastLen);
        EMAIndicator emaTrendSlow = new EMAIndicator(new ClosePriceIndicator(series15m), emaTrendSlowLen);
        var trendFastMTF = new MultiTimeframeIndicator(baseSeries, emaTrendFast);
        var trendSlowMTF = new MultiTimeframeIndicator(baseSeries, emaTrendSlow);

        EMAIndicator emaImpulseFast = new EMAIndicator(new ClosePriceIndicator(series5m), emaImpulseFastLen);
        EMAIndicator emaImpulseSlow = new EMAIndicator(new ClosePriceIndicator(series5m), emaImpulseSlowLen);
        var impulseFastMTF = new MultiTimeframeIndicator(baseSeries, emaImpulseFast);
        var impulseSlowMTF = new MultiTimeframeIndicator(baseSeries, emaImpulseSlow);

        ClosePriceIndicator haClose = new ClosePriceIndicator(heikinSeries60m);
        OpenPriceIndicator haOpen = new OpenPriceIndicator(heikinSeries60m);
        var haCloseMTF = new MultiTimeframeIndicator(baseSeries, haClose);
        var haOpenMTF = new MultiTimeframeIndicator(baseSeries, haOpen);

        Rule trendLongRule = new OverIndicatorRule(trendFastMTF, trendSlowMTF);
        Rule trendShortRule = new UnderIndicatorRule(trendFastMTF, trendSlowMTF);
        Rule impulseLongRule = new OverIndicatorRule(impulseFastMTF, impulseSlowMTF);
        Rule impulseShortRule = new UnderIndicatorRule(impulseFastMTF, impulseSlowMTF);
        Rule heikinBullRule = new OverIndicatorRule(haCloseMTF, haOpenMTF);
        Rule heikinBearRule = new UnderIndicatorRule(haCloseMTF, haOpenMTF);
        Rule volumeRule = new OverIndicatorRule(volumeNumeric, volumeThreshold);
        Rule volatilityRule = new OverIndicatorRule(atrPercent, atrThreshold);

        Rule emaCrossUpRule = new CrossedUpIndicatorRule(emaFast1m, emaSlow1m);
        Rule emaCrossDownRule = new CrossedDownIndicatorRule(emaFast1m, emaSlow1m);
        Rule priceAboveVwapBandRule = new OverIndicatorRule(close, upperBand);
        Rule priceBelowVwapBandRule = new UnderIndicatorRule(close, lowerBand);
        Rule rsiLongRule = new OverIndicatorRule(rsi, rsiBuyLevel);
        Rule rsiShortRule = new UnderIndicatorRule(rsi, rsiSellLevel);

        Rule lossCooldownRule = new LossCooldownRule(20);

        Rule longEntry = new AndRule(emaCrossUpRule, trendLongRule)
                .and(impulseLongRule)
                .and(heikinBullRule)
                .and(priceAboveVwapBandRule)
                .and(rsiLongRule)
                .and(volumeRule)
                .and(volatilityRule)
                .and(lossCooldownRule);

        Rule shortEntry = new AndRule(emaCrossDownRule, trendShortRule)
                .and(impulseShortRule)
                .and(heikinBearRule)
                .and(priceBelowVwapBandRule)
                .and(rsiShortRule)
                .and(volumeRule)
                .and(volatilityRule)
                .and(lossCooldownRule);

        Rule stopLoss = new StopLossRule(close, stopLossPercent);
        Rule takeProfit = new StopGainRule(close, takeProfitPercent);
        Rule trailing = new TrailingStopLossRule(close, numFactory.numOf(trailPercent), 5);
        Rule timeStop = new OpenedPositionMinimumBarCountRule(20);
        Rule exitRule = stopLoss
                .or(takeProfit)
                .or(trailing)
                .or(timeStop);

        var telemetry = new MlTelemetry();

        return new SolanaScalperContext(
                baseSeries,
                series5m,
                series15m,
                heikinSeries60m,
                numFactory,
                close,
                emaFast1m,
                emaSlow1m,
                rsi,
                vwap,
                upperBand,
                lowerBand,
                volumeIndicator,
                volumeSma,
                volumeThreshold,
                atr,
                atrPercent,
                atrThreshold,
                trendFastMTF,
                trendSlowMTF,
                impulseFastMTF,
                impulseSlowMTF,
                haCloseMTF,
                haOpenMTF,
                longEntry,
                shortEntry,
                exitRule,
                rsiBuyLevel,
                rsiSellLevel,
                minAtrPercent,
                stopLossPercent,
                takeProfitPercent,
                trailPercent,
                trailActivationPercent,
                telemetry
        );
    }

        public static Strategy buildScalperStrategy(BarSeries baseSeries,
                                                                                                BarSeries series5m,
                                                                                                BarSeries series15m,
                                                                                                BarSeries heikinSeries60m) {
                SolanaScalperContext context = buildContext(baseSeries, series5m, series15m, heikinSeries60m);
                return buildScalperStrategy(context, MlTradeFilter.noop(), 0.0);
    }

        public static Strategy buildScalperStrategy(SolanaScalperContext context,
                                                                                                MlTradeFilter mlFilter,
                                                                                                double probabilityThreshold) {
                Objects.requireNonNull(context, "context");
                Objects.requireNonNull(mlFilter, "mlFilter");

                Rule entryRule = context.longEntryRule();
                if (mlFilter.isReady() && probabilityThreshold > 0) {
                        entryRule = entryRule.and(new MlApprovalRule(context, mlFilter, probabilityThreshold, Trade.TradeType.BUY));
                }

                return new BaseStrategy("solana-scalper", entryRule, context.exitRule());
    }

    public record SolanaScalperContext(
            BarSeries baseSeries,
            BarSeries series5m,
            BarSeries series15m,
            BarSeries heikinSeries60m,
            NumFactory numFactory,
            ClosePriceIndicator close,
            EMAIndicator emaFast1m,
            EMAIndicator emaSlow1m,
            RSIIndicator rsi,
            VWAPIndicator vwap,
            NumericIndicator upperBand,
            NumericIndicator lowerBand,
            VolumeIndicator volumeIndicator,
            SMAIndicator volumeSma,
            NumericIndicator volumeThreshold,
            ATRIndicator atr,
            NumericIndicator atrPercent,
            Indicator<Num> atrThreshold,
            MultiTimeframeIndicator trendFastMTF,
            MultiTimeframeIndicator trendSlowMTF,
            MultiTimeframeIndicator impulseFastMTF,
            MultiTimeframeIndicator impulseSlowMTF,
            MultiTimeframeIndicator haCloseMTF,
            MultiTimeframeIndicator haOpenMTF,
                        Rule longEntryRule,
                        Rule shortEntryRule,
                        Rule exitRule,
                        double rsiBuyThreshold,
                        double rsiSellThreshold,
                        double minAtrPercent,
                        double stopLossPercent,
                        double takeProfitPercent,
                        double trailPercent,
                        double trailActivationPercent,
                        MlTelemetry telemetry
    ) {
    }
}
