package ai.finance.ta4j.service.catalog;

public enum IndicatorAvailability {
    STABLE,
    BETA,
    EXPERIMENTAL;

    public static IndicatorAvailability fromString(String value) {
        if (value == null) {
            return null;
        }
        return IndicatorAvailability.valueOf(value.trim().toUpperCase());
    }
}
