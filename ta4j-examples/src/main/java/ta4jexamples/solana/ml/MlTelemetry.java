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
package ta4jexamples.solana.ml;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.OptionalDouble;

/**
 * Aggregates basic telemetry about ML trade filter activity so the backtest can
 * report approval behavior and later emit structured JSON.
 */
public final class MlTelemetry {

    private int totalEvaluations;
    private int approvals;
    private int rejections;
    private int nanPassThrough;
    private int bypassed;
    private double probabilitySum;
    private Double minProbability;
    private Double maxProbability;

    public synchronized void recordEvaluation(double probability, double threshold) {
        totalEvaluations++;
        if (Double.isNaN(probability)) {
            nanPassThrough++;
            return;
        }

        probabilitySum += probability;
        minProbability = minProbability == null ? probability : Math.min(minProbability, probability);
        maxProbability = maxProbability == null ? probability : Math.max(maxProbability, probability);

        if (probability >= threshold) {
            approvals++;
        } else {
            rejections++;
        }
    }

    public synchronized void recordBypassed() {
        bypassed++;
    }

    public synchronized MlTelemetrySnapshot snapshot() {
        int scored = approvals + rejections;
        double averageProbability = scored > 0 ? probabilitySum / scored : Double.NaN;
        return new MlTelemetrySnapshot(totalEvaluations, approvals, rejections, nanPassThrough, bypassed,
                minProbability, maxProbability, scored, averageProbability);
    }

    /**
     * Immutable snapshot of the telemetry counters. Methods expose Optional
     * wrappers so callers can safely serialize or log the values.
     */
    public static final class MlTelemetrySnapshot {
        private final int totalEvaluations;
        private final int approvals;
        private final int rejections;
        private final int nanPassThrough;
        private final int bypassed;
        private final Double minProbability;
        private final Double maxProbability;
        private final int scoredEvaluations;
        private final double averageProbability;

        private MlTelemetrySnapshot(int totalEvaluations, int approvals, int rejections, int nanPassThrough,
                int bypassed, Double minProbability, Double maxProbability, int scoredEvaluations,
                double averageProbability) {
            this.totalEvaluations = totalEvaluations;
            this.approvals = approvals;
            this.rejections = rejections;
            this.nanPassThrough = nanPassThrough;
            this.bypassed = bypassed;
            this.minProbability = minProbability;
            this.maxProbability = maxProbability;
            this.scoredEvaluations = scoredEvaluations;
            this.averageProbability = averageProbability;
        }

        public int totalEvaluations() {
            return totalEvaluations;
        }

        public int approvals() {
            return approvals;
        }

        public int rejections() {
            return rejections;
        }

        public int nanPassThrough() {
            return nanPassThrough;
        }

        public int bypassed() {
            return bypassed;
        }

        public int scoredEvaluations() {
            return scoredEvaluations;
        }

        public OptionalDouble averageProbability() {
            return scoredEvaluations > 0 && !Double.isNaN(averageProbability) ? OptionalDouble.of(averageProbability)
                    : OptionalDouble.empty();
        }

        public OptionalDouble minProbability() {
            return minProbability != null ? OptionalDouble.of(minProbability) : OptionalDouble.empty();
        }

        public OptionalDouble maxProbability() {
            return maxProbability != null ? OptionalDouble.of(maxProbability) : OptionalDouble.empty();
        }

        public OptionalDouble approvalRate() {
            return totalEvaluations > 0 ? OptionalDouble.of((double) approvals / totalEvaluations)
                    : OptionalDouble.empty();
        }

        public OptionalDouble rejectionRate() {
            return totalEvaluations > 0 ? OptionalDouble.of((double) rejections / totalEvaluations)
                    : OptionalDouble.empty();
        }

        public Map<String, Object> asMap() {
            Map<String, Object> map = new LinkedHashMap<>();
            map.put("totalEvaluations", totalEvaluations);
            map.put("approvals", approvals);
            map.put("rejections", rejections);
            map.put("nanPassThrough", nanPassThrough);
            map.put("bypassed", bypassed);
            map.put("scoredEvaluations", scoredEvaluations);
            map.put("averageProbability", averageProbability);
            map.put("minProbability", minProbability);
            map.put("maxProbability", maxProbability);
            map.put("approvalRate", approvalRate().orElse(Double.NaN));
            map.put("rejectionRate", rejectionRate().orElse(Double.NaN));
            return map;
        }

        @Override
        public boolean equals(Object o) {
            if (this == o) {
                return true;
            }
            if (!(o instanceof MlTelemetrySnapshot other)) {
                return false;
            }
            return totalEvaluations == other.totalEvaluations && approvals == other.approvals
                    && rejections == other.rejections && nanPassThrough == other.nanPassThrough
                    && bypassed == other.bypassed && Double.compare(other.averageProbability, averageProbability) == 0
                    && Objects.equals(minProbability, other.minProbability)
                    && Objects.equals(maxProbability, other.maxProbability)
                    && scoredEvaluations == other.scoredEvaluations;
        }

        @Override
        public int hashCode() {
            return Objects.hash(totalEvaluations, approvals, rejections, nanPassThrough, bypassed, minProbability,
                    maxProbability, scoredEvaluations, averageProbability);
        }

        @Override
        public String toString() {
            return "MlTelemetrySnapshot" + asMap();
        }
    }
}
