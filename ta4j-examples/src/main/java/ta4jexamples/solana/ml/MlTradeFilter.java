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

import org.ta4j.core.Trade;
import ta4jexamples.solana.SolanaStrategyFactory;

/**
 * Contract for machine-learning trade filters that score potential entries.
 */
public interface MlTradeFilter extends AutoCloseable {

    static MlTradeFilter noop() {
        return new MlTradeFilter() {
            @Override
            public boolean isReady() {
                return false;
            }

            @Override
            public double score(SolanaStrategyFactory.SolanaScalperContext context, int index, Trade.TradeType side) {
                return Double.NaN;
            }

            @Override
            public void close() {
                // no-op
            }
        };
    }

    /**
     * @return {@code true} when the filter has successfully loaded its model and
     *         can score requests.
     */
    boolean isReady();

    /**
     * Computes the approval probability for a trade at the given bar index.
     *
     * @param context shared strategy context
     * @param index   bar index to score
     * @param side    proposed trade direction
     * @return probability between 0 and 1 (or {@link Double#NaN} if unavailable)
     */
    double score(SolanaStrategyFactory.SolanaScalperContext context, int index, Trade.TradeType side);

    @Override
    default void close() {
        // default no-op
    }
}
