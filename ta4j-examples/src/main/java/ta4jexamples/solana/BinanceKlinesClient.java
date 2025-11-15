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

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonParser;
import org.ta4j.core.Bar;
import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBarSeriesBuilder;

import java.io.IOException;
import java.net.Authenticator;
import java.net.InetSocketAddress;
import java.net.PasswordAuthentication;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.SocketAddress;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.time.ZonedDateTime;
import java.util.Arrays;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.Locale;
import java.util.concurrent.TimeUnit;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * Lightweight REST client for Binance spot klines.
 */
public class BinanceKlinesClient {

    public enum Interval {
        MINUTE_1("1m", Duration.ofMinutes(1)), MINUTE_3("3m", Duration.ofMinutes(3)),
        MINUTE_5("5m", Duration.ofMinutes(5)), MINUTE_15("15m", Duration.ofMinutes(15)),
        MINUTE_30("30m", Duration.ofMinutes(30)), HOUR_1("1h", Duration.ofHours(1)), HOUR_2("2h", Duration.ofHours(2)),
        HOUR_4("4h", Duration.ofHours(4)), HOUR_6("6h", Duration.ofHours(6)), HOUR_8("8h", Duration.ofHours(8)),
        HOUR_12("12h", Duration.ofHours(12)), DAY_1("1d", Duration.ofDays(1));

        private final String code;
        private final Duration duration;

        Interval(String code, Duration duration) {
            this.code = code;
            this.duration = duration;
        }

        public String getCode() {
            return code;
        }

        public Duration getDuration() {
            return duration;
        }
    }

    private static final Logger LOGGER = Logger.getLogger(BinanceKlinesClient.class.getName());
    private static final String BASE_URL = "https://api.binance.com/api/v3/klines";
    private static final int MAX_LIMIT = 1000;

    private final HttpClient httpClient;

    public BinanceKlinesClient() {
        this(null);
    }

    public BinanceKlinesClient(ProxyConfig proxyConfig) {
        HttpClient.Builder builder = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10));
        if (proxyConfig != null) {
            builder.proxy(proxyConfig.toProxySelector());
            proxyConfig.authenticator().ifPresent(builder::authenticator);
        }
        this.httpClient = builder.build();
    }

    /**
     * Fetches klines and returns them as a Ta4j {@link BarSeries}.
     *
     * @param symbol   trading pair symbol, e.g. SOLUSDT
     * @param interval binance interval
     * @param from     inclusive start time (UTC)
     * @param to       exclusive end time (UTC)
     * @return filled BarSeries sorted ascending by time
     */
    public BarSeries loadSeries(String symbol, Interval interval, ZonedDateTime from, ZonedDateTime to) {
        Objects.requireNonNull(symbol, "symbol");
        Objects.requireNonNull(interval, "interval");
        Objects.requireNonNull(from, "from");
        Objects.requireNonNull(to, "to");
        if (!from.isBefore(to)) {
            throw new IllegalArgumentException("from must be before to");
        }

        var series = new BaseBarSeriesBuilder().withName(symbol + "-" + interval.getCode()).build();

        long startMs = from.toInstant().toEpochMilli();
        final long endMs = to.toInstant().toEpochMilli();
        long currentStart = startMs;
        int consecutiveEmptyResponses = 0;

        while (currentStart < endMs) {
            long currentEnd = Math.min(endMs, currentStart + interval.getDuration().toMillis() * MAX_LIMIT);
            JsonArray klines = fetchKlines(symbol, interval, currentStart, currentEnd);
            if (klines == null || klines.isEmpty()) {
                consecutiveEmptyResponses++;
                if (consecutiveEmptyResponses >= 3) {
                    LOGGER.warning("Received consecutive empty responses, stopping fetch loop.");
                    break;
                }
                currentStart = currentEnd;
                sleepQuietly(200);
                continue;
            }
            consecutiveEmptyResponses = 0;
            List<Bar> bars = mapToBars(series, klines, interval.getDuration());
            bars.forEach(series::addBar);
            long lastCloseTime = klines.get(klines.size() - 1).getAsJsonArray().get(6).getAsLong();
            currentStart = lastCloseTime + 1;
            sleepQuietly(120);
        }

        return series;
    }

    private JsonArray fetchKlines(String symbol, Interval interval, long startMs, long endMs) {
        try {
            String params = "symbol=" + encode(symbol) + "&interval=" + interval.getCode() + "&startTime=" + startMs
                    + "&endTime=" + endMs + "&limit=" + MAX_LIMIT;
            URI uri = URI.create(BASE_URL + "?" + params);
            HttpRequest request = HttpRequest.newBuilder(uri)
                    .timeout(Duration.ofSeconds(10))
                    .GET()
                    .header("Accept", "application/json")
                    .build();
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() != 200) {
                LOGGER.log(Level.WARNING, "Binance returned status {0} for request {1}",
                        new Object[] { response.statusCode(), uri });
                return null;
            }
            JsonElement element = JsonParser.parseString(response.body());
            if (!element.isJsonArray()) {
                LOGGER.log(Level.WARNING, "Unexpected response from Binance: {0}", response.body());
                return null;
            }
            return element.getAsJsonArray();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            LOGGER.log(Level.SEVERE, "Fetch interrupted", e);
            return null;
        } catch (IOException e) {
            LOGGER.log(Level.SEVERE, "Failed to fetch klines", e);
            return null;
        }
    }

    private static List<Bar> mapToBars(BarSeries series, JsonArray klines, Duration barDuration) {
        List<Bar> bars = new ArrayList<>(klines.size());
        for (JsonElement element : klines) {
            JsonArray kline = element.getAsJsonArray();
            Instant openTime = Instant.ofEpochMilli(kline.get(0).getAsLong());
            Instant rawCloseTime = Instant.ofEpochMilli(kline.get(6).getAsLong());
            Duration rawDuration = Duration.between(openTime, rawCloseTime);
            if (!rawDuration.equals(barDuration)) {
                LOGGER.fine(() -> String.format(Locale.US,
                        "Duration mismatch for kline: open=%s rawClose=%s diff=%dms expected=%dms", openTime,
                        rawCloseTime, rawDuration.toMillis(), barDuration.toMillis()));
            }
            Instant closeTime = rawCloseTime.plusMillis(1);
            Duration effectiveDuration = Duration.between(openTime, closeTime);
            var builder = series.barBuilder()
                    .timePeriod(effectiveDuration)
                    .beginTime(openTime)
                    .endTime(closeTime)
                    .openPrice(kline.get(1).getAsBigDecimal())
                    .highPrice(kline.get(2).getAsBigDecimal())
                    .lowPrice(kline.get(3).getAsBigDecimal())
                    .closePrice(kline.get(4).getAsBigDecimal())
                    .volume(kline.get(5).getAsBigDecimal())
                    .trades(kline.get(8).getAsInt());
            // quote asset volume and taker volume could be mapped to amount if needed
            try {
                bars.add(builder.build());
            } catch (IllegalArgumentException ex) {
                Duration actual = Duration.between(openTime, closeTime);
                String message = String.format(Locale.US,
                        "Failed to build bar: open=%s close=%s rawClose=%s expectedDuration=%dms actual=%dms", openTime,
                        closeTime, rawCloseTime, barDuration.toMillis(), actual.toMillis());
                LOGGER.log(Level.SEVERE, message, ex);
                System.err.println(message);
                throw ex;
            }
        }
        return bars;
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8);
    }

    private static void sleepQuietly(long millis) {
        try {
            TimeUnit.MILLISECONDS.sleep(millis);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    public static final class ProxyConfig {

        private final Proxy.Type type;
        private final String host;
        private final int port;
        private final String username;
        private final char[] password;

        public ProxyConfig(Proxy.Type type, String host, int port, String username, String password) {
            this.type = type != null ? type : Proxy.Type.HTTP;
            if (host == null || host.isBlank()) {
                throw new IllegalArgumentException("proxy host must be provided");
            }
            if (port <= 0) {
                throw new IllegalArgumentException("proxy port must be positive");
            }
            this.host = host;
            this.port = port;
            this.username = (username != null && !username.isBlank()) ? username : null;
            if (this.username != null && password != null) {
                this.password = password.toCharArray();
            } else {
                this.password = new char[0];
            }
        }

        public Proxy.Type type() {
            return type;
        }

        public String host() {
            return host;
        }

        public int port() {
            return port;
        }

        public boolean hasCredentials() {
            return username != null;
        }

        ProxySelector toProxySelector() {
            final Proxy proxy = new Proxy(type, new InetSocketAddress(host, port));
            return new ProxySelector() {
                @Override
                public List<Proxy> select(URI uri) {
                    return List.of(proxy);
                }

                @Override
                public void connectFailed(URI uri, SocketAddress sa, IOException ioe) {
                    LOGGER.log(Level.WARNING, "Proxy connection failed for {0}: {1}",
                            new Object[] { uri, ioe.getMessage() });
                }
            };
        }

        Optional<Authenticator> authenticator() {
            if (username == null) {
                return Optional.empty();
            }
            final String user = username;
            final char[] passCopy = Arrays.copyOf(password, password.length);
            return Optional.of(new Authenticator() {
                @Override
                protected PasswordAuthentication getPasswordAuthentication() {
                    return new PasswordAuthentication(user, passCopy);
                }
            });
        }
    }
}
