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
import java.util.logging.Logger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ArtifactRotationTest {

    private static final Logger LOGGER = Logger.getLogger(ArtifactRotationTest.class.getName());

    @TempDir
    Path tempDir;

    @Test
    void prepareReturnsOriginalWhenMissing() throws IOException {
        Path desired = tempDir.resolve("dataset.csv");
        Path prepared = ArtifactRotation.prepare(desired, LOGGER);
        assertEquals(desired, prepared);
    }

    @Test
    void prepareRotatesSequentially() throws IOException {
        Path desired = tempDir.resolve("dataset.csv");
        Files.writeString(desired, "existing");

        Path firstRotation = ArtifactRotation.prepare(desired, LOGGER);
        assertNotEquals(desired, firstRotation);
        assertTrue(firstRotation.getFileName().toString().matches("dataset_run\\d{2}\\.csv"));

        Files.writeString(firstRotation, "second");
        Path secondRotation = ArtifactRotation.prepare(desired, LOGGER);
        assertNotEquals(desired, secondRotation);
        assertNotEquals(firstRotation, secondRotation);
        assertTrue(secondRotation.getFileName().toString().matches("dataset_run\\d{2}\\.csv"));
    }

    @Test
    void resolveUniqueFileAllocatesWithinDirectory() throws IOException {
        Path initial = ArtifactRotation.resolveUniqueFile(tempDir, "sample", "csv", LOGGER);
        assertEquals("sample.csv", initial.getFileName().toString());

        Files.writeString(initial, "existing");
        Path rotated = ArtifactRotation.resolveUniqueFile(tempDir, "sample", "csv", LOGGER);
        assertNotEquals(initial, rotated);
        assertTrue(rotated.getFileName().toString().startsWith("sample_run"));
    }
}
