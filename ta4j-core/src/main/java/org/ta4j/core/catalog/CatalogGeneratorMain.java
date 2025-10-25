package org.ta4j.core.catalog;

import java.io.IOException;
import java.nio.file.Path;
import java.util.List;

/**
 * Command-line entry point to generate the ta4j indicator catalog as JSON.
 */
public final class CatalogGeneratorMain {

    private CatalogGeneratorMain() {
        // no-op
    }

    public static void main(String[] args) throws IOException {
        if (args.length != 1) {
            System.err.println("Usage: CatalogGeneratorMain <output-file.json>");
            System.exit(1);
        }
        Path output = Path.of(args[0]).toAbsolutePath();
        CatalogGenerator generator = new CatalogGenerator();
        List<IndicatorDescriptor> descriptors = generator.generateDescriptors();
        generator.writeDescriptors(output, descriptors);
        System.out.printf("Generated %d indicator descriptors at %s%n", descriptors.size(), output);
    }
}
