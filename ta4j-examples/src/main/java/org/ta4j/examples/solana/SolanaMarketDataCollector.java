package org.ta4j.examples.solana;

import java.util.logging.Logger;

/**
 * Deprecated placeholder retained for backwards compatibility with old examples.
 * The new Solana tooling lives in the {@code ta4jexamples.solana} package.
 */
@Deprecated
public final class SolanaMarketDataCollector {

    private static final Logger LOGGER = Logger.getLogger(SolanaMarketDataCollector.class.getName());

    private SolanaMarketDataCollector() {
    }

    public static void main(String[] args) {
        LOGGER.info("SolanaMarketDataCollector has moved; use ta4jexamples.solana.BinanceKlinesClient instead.");
    }
}
