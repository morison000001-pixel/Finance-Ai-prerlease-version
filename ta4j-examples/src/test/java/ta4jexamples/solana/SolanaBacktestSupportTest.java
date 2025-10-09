package ta4jexamples.solana;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;
import java.util.logging.Logger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SolanaBacktestSupportTest {

    private static final Logger LOGGER = Logger.getLogger(SolanaBacktestSupportTest.class.getName());

    @TempDir
    Path tempDir;

    @Test
    void resolveDatasetPathFallsBackToMergedArchive() throws IOException {
        Path projectRoot = tempDir;
        Path mergedDir = projectRoot.resolve("solana-datasets/binance_archives/SOLUSDT/1m");
        Files.createDirectories(mergedDir);
        Path mergedFile = mergedDir.resolve("SOLUSDT-1m-2018-01_to_2025-12.csv");
        Files.writeString(mergedFile, "timestamp,open,high,low,close,volume,trades\n");

        String originalUserDir = System.getProperty("user.dir");
        try {
            System.setProperty("user.dir", projectRoot.toString());
            Optional<Path> resolved = SolanaBacktestSupport.resolveDatasetPath(null, LOGGER, "SOLUSDT",
                    BinanceKlinesClient.Interval.MINUTE_1);
            assertTrue(resolved.isPresent());
            assertEquals(mergedFile.toAbsolutePath().normalize(), resolved.get());
        } finally {
            System.setProperty("user.dir", originalUserDir);
        }
    }
}
