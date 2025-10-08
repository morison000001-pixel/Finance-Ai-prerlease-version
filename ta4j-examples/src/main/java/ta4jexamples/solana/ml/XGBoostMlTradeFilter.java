package ta4jexamples.solana.ml;

import org.ta4j.core.Trade;
import ta4jexamples.solana.SolanaStrategyFactory;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * XGBoost-backed trade filter that evaluates the ML gate probability.
 */
public final class XGBoostMlTradeFilter implements MlTradeFilter {

    private final XGBoostJsonPredictor predictor;
    private final Logger logger;

    private XGBoostMlTradeFilter(XGBoostJsonPredictor predictor, Logger logger) {
        this.predictor = predictor;
        this.logger = logger;
    }

    public static MlTradeFilter load(Path modelPath, Logger logger) {
        if (modelPath == null) {
            logger.info("No ML model path provided; ML filter disabled.");
            return MlTradeFilter.noop();
        }
        if (!Files.exists(modelPath)) {
            logger.warning(() -> "ML model file not found at: " + modelPath.toAbsolutePath());
            return MlTradeFilter.noop();
        }
        try (InputStream in = Files.newInputStream(modelPath)) {
            XGBoostJsonPredictor predictor = XGBoostJsonPredictor.load(in);
            logger.info(() -> "Loaded ML model from " + modelPath.toAbsolutePath());
            return new XGBoostMlTradeFilter(predictor, logger);
        } catch (IOException | RuntimeException ex) {
            logger.log(Level.SEVERE, "Failed to load ML model; reverting to rules-only mode.", ex);
            return MlTradeFilter.noop();
        }
    }

    @Override
    public boolean isReady() {
        return predictor != null;
    }

    @Override
    public double score(SolanaStrategyFactory.SolanaScalperContext context, int index, Trade.TradeType side) {
        if (!isReady()) {
            return Double.NaN;
        }
        double[] rawFeatures = MlFeatureVectorBuilder.buildFeatureVector(context, index, side);
        float[] features = new float[rawFeatures.length];
        for (int i = 0; i < rawFeatures.length; i++) {
            double value = rawFeatures[i];
            features[i] = Double.isNaN(value) ? Float.NaN : (float) value;
        }
        try {
            return predictor.predict(features);
        } catch (Exception ex) {
            logger.log(Level.WARNING, "Prediction failed; allowing trade by default.", ex);
            return Double.NaN;
        }
    }
}
