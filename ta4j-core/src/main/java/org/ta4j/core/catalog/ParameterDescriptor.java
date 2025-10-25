package org.ta4j.core.catalog;

import java.util.Objects;

/**
 * Describes a constructor parameter discovered for an indicator.
 */
public record ParameterDescriptor(String name, String type, boolean varArgs) {

    public ParameterDescriptor {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(type, "type");
    }
}
