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
package ta4jexamples.solana.ml;

import org.ta4j.core.Indicator;
import org.ta4j.core.Trade;
import org.ta4j.core.num.Num;
import ta4jexamples.solana.SolanaStrategyFactory;

import java.util.Arrays;
import java.util.List;

/**
 * Builds feature vectors aligned with the training pipeline ordering.
 */
public final class MlFeatureVectorBuilder {

    private MlFeatureVectorBuilder() {
    }

    /**
     * Ordered feature column names; must remain in sync with the Python trainer.
     */
    public static final List<String> FEATURE_COLUMNS = List.of("side", "close", "ema_fast", "ema_slow", "rsi", "vwap",
            "upper_band", "lower_band", "volume", "volume_sma", "volume_threshold", "atr", "atr_percent",
            "atr_threshold", "trend_fast_mtf", "trend_slow_mtf", "impulse_fast_mtf", "impulse_slow_mtf", "ha_close_mtf",
            "ha_open_mtf", "volume_ok", "volatility_ok", "trend_long", "impulse_long", "bias_long",
            "price_above_vwap_band", "price_below_vwap_band", "rsi_buy_threshold", "rsi_sell_threshold",
            "rsi_above_buy", "rsi_below_sell");

    public static int featureCount() {
        return FEATURE_COLUMNS.size();
    }

    public static double[] buildFeatureVector(SolanaStrategyFactory.SolanaScalperContext context, int index,
            Trade.TradeType side) {
        double[] features = new double[featureCount()];
        Arrays.fill(features, Double.NaN);

        double sideValue = side == Trade.TradeType.BUY ? 1.0 : 0.0;
        features[0] = sideValue;

        features[1] = value(context.close(), index);
        features[2] = value(context.emaFast1m(), index);
        features[3] = value(context.emaSlow1m(), index);
        features[4] = value(context.rsi(), index);
        features[5] = value(context.vwap(), index);
        features[6] = value(context.upperBand(), index);
        features[7] = value(context.lowerBand(), index);
        features[8] = value(context.volumeIndicator(), index);
        features[9] = value(context.volumeSma(), index);
        features[10] = value(context.volumeThreshold(), index);
        features[11] = value(context.atr(), index);
        features[12] = value(context.atrPercent(), index);
        features[13] = value(context.atrThreshold(), index);
        features[14] = value(context.trendFastMTF(), index);
        features[15] = value(context.trendSlowMTF(), index);
        features[16] = value(context.impulseFastMTF(), index);
        features[17] = value(context.impulseSlowMTF(), index);
        features[18] = value(context.haCloseMTF(), index);
        features[19] = value(context.haOpenMTF(), index);

        Num volume = context.volumeIndicator().getValue(index);
        Num volumeThreshold = context.volumeThreshold().getValue(index);
        Num atrPercent = context.atrPercent().getValue(index);
        Num atrThreshold = context.atrThreshold().getValue(index);
        Num trendFast = context.trendFastMTF().getValue(index);
        Num trendSlow = context.trendSlowMTF().getValue(index);
        Num impulseFast = context.impulseFastMTF().getValue(index);
        Num impulseSlow = context.impulseSlowMTF().getValue(index);
        Num haClose = context.haCloseMTF().getValue(index);
        Num haOpen = context.haOpenMTF().getValue(index);
        Num close = context.close().getValue(index);
        Num upperBand = context.upperBand().getValue(index);
        Num lowerBand = context.lowerBand().getValue(index);
        Num rsi = context.rsi().getValue(index);
        Num rsiBuyNum = context.numFactory().numOf(context.rsiBuyThreshold());
        Num rsiSellNum = context.numFactory().numOf(context.rsiSellThreshold());

        features[20] = boolToDouble(volume != null && volumeThreshold != null && volume.isGreaterThan(volumeThreshold));
        features[21] = boolToDouble(atrPercent != null && atrThreshold != null
                && (atrPercent.isGreaterThan(atrThreshold) || atrPercent.isEqual(atrThreshold)));
        features[22] = boolToDouble(trendFast != null && trendSlow != null && trendFast.isGreaterThan(trendSlow));
        features[23] = boolToDouble(
                impulseFast != null && impulseSlow != null && impulseFast.isGreaterThan(impulseSlow));
        features[24] = boolToDouble(haClose != null && haOpen != null && haClose.isGreaterThan(haOpen));
        features[25] = boolToDouble(close != null && upperBand != null && close.isGreaterThan(upperBand));
        features[26] = boolToDouble(close != null && lowerBand != null && close.isLessThan(lowerBand));
        features[27] = context.rsiBuyThreshold();
        features[28] = context.rsiSellThreshold();
        features[29] = boolToDouble(rsi != null && rsi.isGreaterThan(rsiBuyNum));
        features[30] = boolToDouble(rsi != null && rsi.isLessThan(rsiSellNum));

        return features;
    }

    private static double value(Indicator<? extends Num> indicator, int index) {
        if (indicator == null) {
            return Double.NaN;
        }
        Num val = indicator.getValue(index);
        return val != null ? val.doubleValue() : Double.NaN;
    }

    private static double boolToDouble(boolean flag) {
        return flag ? 1.0 : 0.0;
    }
}
