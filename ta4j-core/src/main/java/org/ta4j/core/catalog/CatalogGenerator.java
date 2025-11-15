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

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.ObjectWriter;
import org.reflections.Reflections;
import org.reflections.scanners.Scanners;
import org.reflections.util.ConfigurationBuilder;
import org.ta4j.core.Indicator;

import java.io.IOException;
import java.lang.reflect.Constructor;
import java.lang.reflect.Modifier;
import java.lang.reflect.Parameter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;

/**
 * Scans the ta4j indicator packages and produces machine-readable catalog
 * metadata.
 */
public final class CatalogGenerator {

    private static final ObjectMapper MAPPER = new ObjectMapper().findAndRegisterModules();

    private final Set<String> basePackages;

    public CatalogGenerator() {
        this(Set.of("org.ta4j.core.indicators"));
    }

    public CatalogGenerator(Set<String> basePackages) {
        this.basePackages = Set.copyOf(Objects.requireNonNull(basePackages, "basePackages"));
    }

    /**
     * Generates descriptors for all concrete indicators reachable from the
     * configured packages.
     */
    public List<IndicatorDescriptor> generateDescriptors() {
        Reflections reflections = new Reflections(new ConfigurationBuilder().setScanners(Scanners.SubTypes)
                .forPackages(basePackages.toArray(String[]::new)));

        Set<Class<? extends Indicator<?>>> indicatorTypes = new TreeSet<>(Comparator.comparing(Class::getName));
        indicatorTypes.addAll(reflections.getSubTypesOf(castIndicator()));

        List<IndicatorDescriptor> descriptors = new ArrayList<>();
        for (Class<? extends Indicator<?>> indicatorType : indicatorTypes) {
            if (indicatorType == null) {
                continue;
            }
            if (indicatorType.getName().contains("$")) {
                continue; // skip inner classes to avoid synthetic noise
            }
            boolean abstractClass = Modifier.isAbstract(indicatorType.getModifiers());
            List<ConstructorDescriptor> constructors = buildConstructorDescriptors(indicatorType);
            List<String> interfaces = buildInterfaces(indicatorType);
            IndicatorDescriptor descriptor = new IndicatorDescriptor(buildId(indicatorType.getSimpleName()),
                    indicatorType.getName(), indicatorType.getSimpleName(), indicatorType.getPackageName(),
                    abstractClass, interfaces, constructors);
            descriptors.add(descriptor);
        }

        descriptors.sort(Comparator.comparing(IndicatorDescriptor::id));
        return descriptors;
    }

    /**
     * Serializes the provided descriptors as pretty-printed JSON to the target
     * path.
     */
    public void writeDescriptors(Path target, List<IndicatorDescriptor> descriptors) throws IOException {
        Objects.requireNonNull(target, "target");
        Objects.requireNonNull(descriptors, "descriptors");
        ObjectWriter writer = MAPPER.writerWithDefaultPrettyPrinter();
        Files.createDirectories(target.getParent());
        writer.writeValue(target.toFile(), descriptors);
    }

    @SuppressWarnings("unchecked")
    private static Class<? extends Indicator<?>> castIndicator() {
        return (Class<? extends Indicator<?>>) (Class<?>) Indicator.class;
    }

    private static List<ConstructorDescriptor> buildConstructorDescriptors(Class<?> indicatorType) {
        Constructor<?>[] publicConstructors = indicatorType.getConstructors();
        if (publicConstructors.length == 0) {
            return List.of();
        }
        List<ConstructorDescriptor> descriptors = new ArrayList<>(publicConstructors.length);
        for (Constructor<?> constructor : publicConstructors) {
            Parameter[] parameters = constructor.getParameters();
            List<ParameterDescriptor> parameterDescriptors = new ArrayList<>(parameters.length);
            for (Parameter parameter : parameters) {
                parameterDescriptors.add(new ParameterDescriptor(parameter.getName(), parameter.getType().getName(),
                        parameter.isVarArgs()));
            }
            descriptors.add(new ConstructorDescriptor(List.copyOf(parameterDescriptors)));
        }
        return List.copyOf(descriptors);
    }

    private static List<String> buildInterfaces(Class<?> indicatorType) {
        LinkedHashSet<String> interfaces = new LinkedHashSet<>();
        Class<?> cursor = indicatorType;
        while (cursor != null && cursor != Object.class) {
            for (Class<?> iface : cursor.getInterfaces()) {
                interfaces.add(iface.getName());
            }
            cursor = cursor.getSuperclass();
        }
        return interfaces.stream().collect(Collectors.toUnmodifiableList());
    }

    private static String buildId(String simpleName) {
        String base = simpleName.replaceAll("Indicator$", "");
        String withUnderscores = base.replaceAll("([a-z0-9])([A-Z])", "$1_$2")
                .replaceAll("([A-Z]+)([A-Z][a-z])", "$1_$2");
        return withUnderscores.toLowerCase(Locale.ROOT);
    }
}
