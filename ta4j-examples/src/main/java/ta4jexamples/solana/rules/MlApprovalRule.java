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
package ta4jexamples.solana.rules;

import org.ta4j.core.Trade;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.rules.AbstractRule;
import ta4jexamples.solana.SolanaStrategyFactory;
import ta4jexamples.solana.ml.MlTelemetry;
import ta4jexamples.solana.ml.MlTradeFilter;

import java.util.Objects;

/**
 * Gate rule that requires the ML filter to approve a trade before entry.
 */
public final class MlApprovalRule extends AbstractRule {

    private final SolanaStrategyFactory.SolanaScalperContext context;
    private final MlTradeFilter filter;
    private final double threshold;
    private final Trade.TradeType side;

    public MlApprovalRule(SolanaStrategyFactory.SolanaScalperContext context, MlTradeFilter filter, double threshold,
            Trade.TradeType side) {
        this.context = Objects.requireNonNull(context, "context");
        this.filter = Objects.requireNonNull(filter, "filter");
        this.threshold = threshold;
        this.side = Objects.requireNonNull(side, "side");
    }

    @Override
    public boolean isSatisfied(int index, TradingRecord tradingRecord) {
        MlTelemetry telemetry = context.telemetry();
        if (!filter.isReady()) {
            telemetry.recordBypassed();
            return true;
        }
        double probability = filter.score(context, index, side);
        boolean approved = Double.isNaN(probability) || probability >= threshold;
        telemetry.recordEvaluation(probability, threshold);
        return approved;
    }
}
