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

    public MlApprovalRule(SolanaStrategyFactory.SolanaScalperContext context,
                          MlTradeFilter filter,
                          double threshold,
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
