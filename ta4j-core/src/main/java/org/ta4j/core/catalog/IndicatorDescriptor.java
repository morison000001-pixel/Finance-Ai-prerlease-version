package org.ta4j.core.catalog;

import java.util.List;
import java.util.Objects;

/**
 * Captures metadata about a ta4j indicator that can be consumed by external tooling.
 */
public record IndicatorDescriptor(
        String id,
        String className,
        String simpleName,
        String packageName,
        boolean abstractClass,
        List<String> interfaces,
        List<ConstructorDescriptor> constructors
) {

    public IndicatorDescriptor {
        Objects.requireNonNull(id, "id");
        Objects.requireNonNull(className, "className");
        Objects.requireNonNull(simpleName, "simpleName");
        Objects.requireNonNull(packageName, "packageName");
        Objects.requireNonNull(interfaces, "interfaces");
        Objects.requireNonNull(constructors, "constructors");
    }
}
