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
