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
package org.ta4j.core.catalog;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class CatalogGeneratorTest {

    @TempDir
    Path tempDir;

    @Test
    void generatesDescriptorsForCoreIndicators() {
        CatalogGenerator generator = new CatalogGenerator();

        List<IndicatorDescriptor> descriptors = generator.generateDescriptors();

        assertThat(descriptors).isNotEmpty();
        assertThat(descriptors)
                .anyMatch(descriptor -> descriptor.className().equals("org.ta4j.core.indicators.RSIIndicator"));

        IndicatorDescriptor rsi = descriptors.stream()
                .filter(descriptor -> descriptor.className().equals("org.ta4j.core.indicators.RSIIndicator"))
                .findFirst()
                .orElseThrow();

        assertThat(rsi.id()).isEqualTo("rsi");
        assertThat(rsi.abstractClass()).isFalse();
        assertThat(rsi.constructors()).isNotNull();
    }

    @Test
    void writesDescriptorsToJsonFile() throws IOException {
        CatalogGenerator generator = new CatalogGenerator();
        List<IndicatorDescriptor> descriptors = generator.generateDescriptors();
        Path output = tempDir.resolve("catalog.json");

        generator.writeDescriptors(output, descriptors);

        assertThat(Files.exists(output)).isTrue();
        String content = Files.readString(output);
        assertThat(content).contains("\"className\"");
        assertThat(content).contains("\"org.ta4j.core.indicators.RSIIndicator\"");
    }
}
