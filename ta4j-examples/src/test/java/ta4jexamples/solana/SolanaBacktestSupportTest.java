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
