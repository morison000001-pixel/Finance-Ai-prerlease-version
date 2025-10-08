package ta4jexamples.solana.rules;

import org.ta4j.core.Position;
import org.ta4j.core.Rule;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.rules.AbstractRule;

/**
 * Prevents new entries for a configurable number of bars after the most recent losing trade.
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
