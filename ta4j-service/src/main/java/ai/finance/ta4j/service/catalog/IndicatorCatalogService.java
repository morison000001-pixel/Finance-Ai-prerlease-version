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
package ai.finance.ta4j.service.catalog;

import java.time.OffsetDateTime;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

import org.springframework.stereotype.Service;

@Service
public class IndicatorCatalogService {

    private static final List<IndicatorDefinition> INDICATORS = List.of(
            new IndicatorDefinition("ta.sma_cross.v1", "تقاطع میانگین متحرک", "روند",
                    "تشخیص تغییر روند با استفاده از تقاطع SMA نمایی سه‌گانه.", List.of("1H", "4H", "1D"),
                    List.of("bullish_breakout", "bearish_reversal"), List.of("trend", "momentum", "swing"),
                    IndicatorAvailability.STABLE, "ohlcv.core"),
            new IndicatorDefinition("ta.macd_press.v2", "فشار MACD", "مومنتوم",
                    "تحلیل واگرایی هیستوگرام MACD جهت تشخیص فشردگی انرژی بازار.", List.of("4H", "1D"),
                    List.of("momentum_squeeze"), List.of("momentum", "volatility"), IndicatorAvailability.BETA,
                    "indicator.macd_enhanced"),
            new IndicatorDefinition("ta.rsi_regime.v1", "ریژیم RSI تطبیقی", "نوسان‌گیر",
                    "RSI پویا با تنظیم خودکار آستانه‌ها بر اساس محیط نوسان.", List.of("1H", "1D"),
                    List.of("mean_reversion"), List.of("oscillator", "adaptive"), IndicatorAvailability.STABLE,
                    "indicator.rsi_regime"),
            new IndicatorDefinition("ml.sequence_break.v1", "شکست دنباله‌ای ML", "هوش مصنوعی",
                    "مدل دنباله‌ای LSTM برای تشخیص شکست سطوح و شکست ترند.", List.of("15M", "1H"),
                    List.of("breakout", "structure_break"), List.of("machine-learning", "lstm", "regime-detection"),
                    IndicatorAvailability.EXPERIMENTAL, "ml.sequence_break"),
            new IndicatorDefinition("psy.relief_index.v1", "شاخص رهایی احساسات", "روانشناسی بازار",
                    "ترکیب داده‌های احساسات و توییتر برای سنجش شدت فشار روانی.", List.of("1D"),
                    List.of("sentiment_extreme"), List.of("sentiment", "alt-data"), IndicatorAvailability.BETA,
                    "telemetry.sentiment"),
            new IndicatorDefinition("fusion.signal_matrix.v1", "ماتریس فیوژن سیگنال", "فیوژن",
                    "ترکیب سیگنال‌های تکنیکال و احساسات با امتیازدهی وزنی پویا.", List.of("4H", "1D"),
                    List.of("fusion_score"), List.of("fusion", "risk"), IndicatorAvailability.STABLE, "fusion.core"));

    private static final List<StrategyDefinition> STRATEGIES = List.of(
            new StrategyDefinition("strategy.swing_guard.v1", "سویینگ گارد",
                    "استراتژی سویینگ مبتنی بر ترکیب تقاطع میانگین‌ها و فیوژن ریسک.",
                    List.of("ta.sma_cross.v1", "fusion.signal_matrix.v1"), "کریپتو - BTC/ETH", "medium",
                    new StrategyPerformance(0.28, -0.13, 1.9, 340, "ژانویه ۲۰۲۲ تا مارس ۲۰۲۴"),
                    List.of("swing", "risk-balanced")),
            new StrategyDefinition("strategy.breakout_shield.v2", "بریک‌اوت شیلد",
                    "رهیافت شکست ساختار با تأیید ML و فشردگی MACD.",
                    List.of("ml.sequence_break.v1", "ta.macd_press.v2"), "فارکس - EURUSD / GBPUSD", "high",
                    new StrategyPerformance(0.41, -0.19, 1.6, 220, "۲۰۲۱ تا ۲۰۲۴"), List.of("breakout", "ml")),
            new StrategyDefinition("strategy.sentiment_buffer.v1", "بافر احساسات",
                    "معامله معکوس بر اساس افراط احساسات با محافظت فیوژن.",
                    List.of("psy.relief_index.v1", "fusion.signal_matrix.v1"), "شاخص‌ها - S&P 500", "low",
                    new StrategyPerformance(0.18, -0.07, 2.1, 510, "۲۰۱۹ تا ۲۰۲۴"),
                    List.of("mean-reversion", "sentiment")));

    public IndicatorExplorerSnapshot getSnapshot(CatalogQuery query) {
        List<IndicatorDefinition> filteredIndicators = INDICATORS.stream()
                .filter(indicator -> matchesCategory(indicator, query.category()))
                .filter(indicator -> matchesAvailability(indicator, query.availability()))
                .filter(indicator -> matchesTimeframe(indicator, query.timeframe()))
                .filter(indicator -> matchesSearch(indicator, query.search()))
                .sorted(Comparator.comparing(IndicatorDefinition::name, Comparator.nullsLast(String::compareTo)))
                .toList();

        Set<String> indicatorIds = filteredIndicators.stream().map(IndicatorDefinition::id).collect(Collectors.toSet());

        List<StrategyDefinition> filteredStrategies = STRATEGIES.stream()
                .filter(strategy -> query.includeAllStrategies()
                        || strategy.indicators().stream().anyMatch(indicatorIds::contains))
                .sorted(Comparator.comparing(StrategyDefinition::name, Comparator.nullsLast(String::compareTo)))
                .toList();

        return new IndicatorExplorerSnapshot(OffsetDateTime.now(), "mock-2024.04", filteredIndicators,
                filteredStrategies);
    }

    public SignalExecutionResponse executeSignal(SignalExecutionRequest request) {
        if (request == null || request.indicatorId() == null || request.indicatorId().isBlank()) {
            throw new IllegalArgumentException("indicatorId is required");
        }
        if (request.timeframe() == null || request.timeframe().isBlank()) {
            throw new IllegalArgumentException("timeframe is required");
        }
        if (request.symbol() == null || request.symbol().isBlank()) {
            throw new IllegalArgumentException("symbol is required");
        }

        // TODO: integrate with ta4j execution pipeline (queue job / synchronous
        // execution)
        return SignalExecutionResponse.accepted();
    }

    private boolean matchesCategory(IndicatorDefinition indicator, String category) {
        if (category == null || category.isBlank()) {
            return true;
        }
        return category.equalsIgnoreCase(indicator.category());
    }

    private boolean matchesAvailability(IndicatorDefinition indicator, String availability) {
        if (availability == null || availability.isBlank()) {
            return true;
        }
        try {
            return indicator.availability() == IndicatorAvailability.fromString(availability);
        } catch (IllegalArgumentException ex) {
            return false;
        }
    }

    private boolean matchesTimeframe(IndicatorDefinition indicator, String timeframe) {
        if (timeframe == null || timeframe.isBlank()) {
            return true;
        }
        return indicator.defaultTimeframes().stream().anyMatch(timeframe::equalsIgnoreCase);
    }

    private boolean matchesSearch(IndicatorDefinition indicator, String search) {
        if (search == null || search.isBlank()) {
            return true;
        }
        String needle = search.toLowerCase(Locale.ROOT);
        String haystack = String
                .join(" ", nonNull(indicator.name()), nonNull(indicator.description()), nonNull(indicator.category()),
                        String.join(" ", indicator.tags()), String.join(" ", indicator.signalTypes()))
                .toLowerCase(Locale.ROOT);
        return haystack.contains(needle);
    }

    private String nonNull(String value) {
        return Objects.requireNonNullElse(value, "");
    }

    public record CatalogQuery(String category, String availability, String timeframe, String search,
            boolean includeAllStrategies) {
        public static CatalogQuery from(Map<String, String> params) {
            Map<String, String> decoded = params.entrySet()
                    .stream()
                    .collect(Collectors.toMap(Map.Entry::getKey, entry -> decode(entry.getValue()),
                            (left, right) -> right));

            boolean includeAllStrategies = Boolean.parseBoolean(decoded.getOrDefault("includeAllStrategies", "false"));
            return new CatalogQuery(decoded.get("category"), decoded.get("availability"), decoded.get("timeframe"),
                    decoded.get("search"), includeAllStrategies);
        }

        private static String decode(String value) {
            if (value == null) {
                return null;
            }
            return org.springframework.web.util.UriUtils.decode(value, java.nio.charset.StandardCharsets.UTF_8);
        }
    }

    public record SignalExecutionRequest(String indicatorId, String timeframe, String symbol,
            Map<String, Object> parameters) {
    }

    public record SignalExecutionResponse(String jobId, String status) {
        public static SignalExecutionResponse accepted() {
            return new SignalExecutionResponse(UUID.randomUUID().toString(), "accepted");
        }
    }
}
