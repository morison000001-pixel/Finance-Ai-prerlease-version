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

import org.ta4j.core.Position;
import org.ta4j.core.Rule;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.rules.AbstractRule;

/**
 * Prevents new entries for a configurable number of bars after the most recent
 * losing trade.
 */
public class LossCooldownRule extends AbstractRule {

    private final int cooldownBars;

    public LossCooldownRule(int cooldownBars) {
        this.cooldownBars = Math.max(0, cooldownBars);
    }

    @Override
    public boolean isSatisfied(int index, TradingRecord tradingRecord) {
        if (cooldownBars == 0 || tradingRecord == null) {
            boolean satisfied = true;
            traceIsSatisfied(index, satisfied);
            return satisfied;
        }

        int lastLosingExitIndex = -1;
        for (Position position : tradingRecord.getPositions()) {
            if (!position.isClosed() || position.getExit() == null) {
                continue;
            }
            int exitIndex = position.getExit().getIndex();
            if (exitIndex >= index) {
                continue;
            }

            if (position.getProfit().isNegative() && exitIndex > lastLosingExitIndex) {
                lastLosingExitIndex = exitIndex;
            }
        }

        boolean satisfied = lastLosingExitIndex < 0 || (index - lastLosingExitIndex) >= cooldownBars;
        traceIsSatisfied(index, satisfied);
        return satisfied;
    }
}
