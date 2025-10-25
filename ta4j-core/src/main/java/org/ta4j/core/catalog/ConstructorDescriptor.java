package org.ta4j.core.catalog;

import java.util.List;
import java.util.Objects;

/**
 * Represents a public constructor for a discovered indicator class.
 */
public record ConstructorDescriptor(List<ParameterDescriptor> parameters) {

    public ConstructorDescriptor {
        Objects.requireNonNull(parameters, "parameters");
    }
}
