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
            public double score(SolanaStrategyFactory.SolanaScalperContext context,
                                 int index,
                                 Trade.TradeType side) {
                return Double.NaN;
            }

            @Override
            public void close() {
                // no-op
            }
        };
    }

    /**
     * @return {@code true} when the filter has successfully loaded its model and can
     *         score requests.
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
