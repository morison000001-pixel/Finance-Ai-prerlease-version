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
        XGBoostJsonPredictor predictor = null;

        if (modelPath != null) {
            predictor = loadFromFilesystem(modelPath, logger);
        } else {
            logger.info("No ML model path provided; attempting to load from classpath.");
        }

        if (predictor == null) {
            predictor = loadFromClasspath("models/solana_scalper_xgb.json", logger);
        }

        if (predictor == null) {
            logger.warning("ML filter disabled; no model could be loaded from filesystem or classpath.");
            return MlTradeFilter.noop();
        }

        return new XGBoostMlTradeFilter(predictor, logger);
    }

    private static XGBoostJsonPredictor loadFromFilesystem(Path modelPath, Logger logger) {
        if (!Files.exists(modelPath)) {
            logger.warning(() -> "ML model file not found at: " + modelPath.toAbsolutePath());
            return null;
        }
        try (InputStream in = Files.newInputStream(modelPath)) {
            logger.info(() -> "Loaded ML model from " + modelPath.toAbsolutePath());
            return XGBoostJsonPredictor.load(in);
        } catch (IOException | RuntimeException ex) {
            logger.log(Level.SEVERE, "Failed to load ML model from filesystem.", ex);
            return null;
        }
    }

    private static XGBoostJsonPredictor loadFromClasspath(String resourceName, Logger logger) {
        try (InputStream in = XGBoostMlTradeFilter.class.getClassLoader().getResourceAsStream(resourceName)) {
            if (in == null) {
                logger.fine(() -> "Classpath resource not found for ML model: " + resourceName);
                return null;
            }
            logger.info(() -> "Loaded ML model from classpath resource: " + resourceName);
            return XGBoostJsonPredictor.load(in);
        } catch (IOException | RuntimeException ex) {
            logger.log(Level.SEVERE, "Failed to load ML model from classpath resource: " + resourceName, ex);
            return null;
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
