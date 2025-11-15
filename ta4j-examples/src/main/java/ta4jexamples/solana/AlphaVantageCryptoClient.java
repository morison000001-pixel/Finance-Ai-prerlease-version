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
package ta4jexamples.solana;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBarSeriesBuilder;

import java.io.IOException;
import java.math.BigDecimal;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.logging.Logger;

/**
 * Minimal Alpha Vantage client focussed on the DIGITAL_CURRENCY_DAILY endpoint.
 * <p>
 * The free Alpha Vantage plan allows 5 requests per minute / 500 per day
 * (subject to change). Each DIGITAL_CURRENCY_DAILY call returns the full daily
 * history for the requested crypto/fiat pair (typically 7+ years for SOL/USDT
 * as of 2025) in a single response.
 */
public class AlphaVantageCryptoClient {

    private static final Logger LOGGER = Logger.getLogger(AlphaVantageCryptoClient.class.getName());
    private static final String BASE_URL = "https://www.alphavantage.co/query";
    private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(20);

    private final HttpClient httpClient;

    public AlphaVantageCryptoClient() {
        this(HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build());
    }

    AlphaVantageCryptoClient(HttpClient httpClient) {
        this.httpClient = Objects.requireNonNull(httpClient, "httpClient");
    }

    /**
     * Downloads the full daily history for the provided crypto symbol/market pair.
     *
     * @param symbol the base asset ticker, e.g. "SOL"
     * @param market the quote fiat/crypto ticker, e.g. "USD"
     * @param apiKey Alpha Vantage API key (required)
     * @return a BarSeries sorted chronologically (oldest first)
     * @throws IOException          if the HTTP request fails
     * @throws InterruptedException if the calling thread is interrupted
     */
    public BarSeries loadDailySeries(String symbol, String market, String apiKey)
            throws IOException, InterruptedException {
        Objects.requireNonNull(symbol, "symbol");
        Objects.requireNonNull(market, "market");
        Objects.requireNonNull(apiKey, "apiKey");

        String params = "function=DIGITAL_CURRENCY_DAILY" + "&symbol=" + encode(symbol.toUpperCase(Locale.ROOT))
                + "&market=" + encode(market.toUpperCase(Locale.ROOT)) + "&apikey=" + encode(apiKey);
        URI uri = URI.create(BASE_URL + "?" + params);

        HttpRequest request = HttpRequest.newBuilder(uri)
                .timeout(REQUEST_TIMEOUT)
                .header("Accept", "application/json")
                .GET()
                .build();

        HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
        if (response.statusCode() != 200) {
            throw new IOException("Alpha Vantage returned status " + response.statusCode() + " for " + uri);
        }

        JsonObject root = JsonParser.parseString(response.body()).getAsJsonObject();
        if (root.has("Note")) {
            LOGGER.warning(() -> "Alpha Vantage note: " + root.get("Note").getAsString());
        }
        if (root.has("Error Message")) {
            throw new IOException("Alpha Vantage error: " + root.get("Error Message").getAsString());
        }

        JsonObject timeSeries = Optional.ofNullable(root.getAsJsonObject("Time Series (Digital Currency Daily)"))
                .orElseThrow(
                        () -> new IOException("DIGITAL_CURRENCY_DAILY payload missing from Alpha Vantage response"));

        List<DailyValue> entries = new ArrayList<>(timeSeries.size());
        for (Map.Entry<String, JsonElement> entry : timeSeries.entrySet()) {
            LocalDate date = LocalDate.parse(entry.getKey());
            JsonObject values = entry.getValue().getAsJsonObject();
            BigDecimal open = getUsdValue(values, "1b. open (USD)");
            BigDecimal high = getUsdValue(values, "2b. high (USD)");
            BigDecimal low = getUsdValue(values, "3b. low (USD)");
            BigDecimal close = getUsdValue(values, "4b. close (USD)");
            BigDecimal volume = getRawValue(values, "5. volume");
            BigDecimal marketCap = getUsdValue(values, "6. market cap (USD)");
            entries.add(new DailyValue(date, open, high, low, close, volume, marketCap));
        }

        entries.sort(Comparator.comparing(DailyValue::date));
        BarSeries series = new BaseBarSeriesBuilder()
                .withName(symbol.toUpperCase(Locale.ROOT) + market.toUpperCase(Locale.ROOT) + "-AV-Daily")
                .build();
        for (DailyValue entry : entries) {
            ZonedDateTime begin = entry.date().atStartOfDay(ZoneOffset.UTC);
            ZonedDateTime end = begin.plusDays(1);
            var builder = series.barBuilder()
                    .timePeriod(Duration.ofDays(1))
                    .beginTime(begin.toInstant())
                    .endTime(end.toInstant())
                    .openPrice(entry.open())
                    .highPrice(entry.high())
                    .lowPrice(entry.low())
                    .closePrice(entry.close());
            if (entry.volume() != null) {
                builder.volume(entry.volume());
            }
            if (entry.marketCap() != null) {
                builder.amount(entry.marketCap());
            }
            series.addBar(builder.build());
        }
        return series;
    }

    private static BigDecimal getUsdValue(JsonObject values, String key) {
        if (!values.has(key)) {
            return null;
        }
        return new BigDecimal(values.get(key).getAsString());
    }

    private static BigDecimal getRawValue(JsonObject values, String key) {
        if (!values.has(key)) {
            return null;
        }
        return new BigDecimal(values.get(key).getAsString());
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8);
    }

    private record DailyValue(LocalDate date, BigDecimal open, BigDecimal high, BigDecimal low, BigDecimal close,
            BigDecimal volume, BigDecimal marketCap) {
    }
}
