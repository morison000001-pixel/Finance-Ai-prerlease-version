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

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;
import java.util.Objects;
import java.util.logging.Logger;

/**
 * Shared helpers that generate unique artifact file names when a run attempts
 * to reuse an existing output path. Rotation keeps previous artifacts intact
 * while avoiding FileAlreadyExistsException from CREATE_NEW writers.
 */
final class ArtifactRotation {

    private static final int MAX_ATTEMPTS = 1000;

    private ArtifactRotation() {
    }

    static Path prepare(Path desiredPath, Logger logger) throws IOException {
        Objects.requireNonNull(desiredPath, "desiredPath");
        if (desiredPath.getParent() != null) {
            Files.createDirectories(desiredPath.getParent());
        }
        if (!Files.exists(desiredPath)) {
            return desiredPath;
        }

        String fileName = desiredPath.getFileName().toString();
        int extIndex = fileName.lastIndexOf('.');
        String baseName = extIndex > 0 ? fileName.substring(0, extIndex) : fileName;
        String extension = extIndex > 0 ? fileName.substring(extIndex) : "";

        for (int attempt = 1; attempt < MAX_ATTEMPTS; attempt++) {
            String rotatedName = String.format(Locale.US, "%s_run%02d%s", baseName, attempt, extension);
            Path rotatedPath = desiredPath.resolveSibling(rotatedName);
            if (!Files.exists(rotatedPath)) {
                if (logger != null) {
                    String original = desiredPath.getFileName().toString();
                    String chosen = rotatedPath.getFileName().toString();
                    logger.warning(() -> String.format(Locale.US, "Existing artifact %s detected; rotating to %s",
                            original, chosen));
                }
                return rotatedPath;
            }
        }

        throw new IOException("Unable to allocate unique filename under " + desiredPath.getParent());
    }

    static Path resolveUniqueFile(Path directory, String baseName, String extension, Logger logger) throws IOException {
        Objects.requireNonNull(directory, "directory");
        Objects.requireNonNull(baseName, "baseName");
        Objects.requireNonNull(extension, "extension");

        if (!extension.startsWith(".")) {
            extension = "." + extension;
        }

        if (!Files.exists(directory)) {
            Files.createDirectories(directory);
        }

        Path desired = directory.resolve(baseName + extension);
        return prepare(desired, logger);
    }
}
