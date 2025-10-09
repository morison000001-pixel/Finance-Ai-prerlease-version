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
