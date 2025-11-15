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

import org.ta4j.core.BarSeries;
import org.ta4j.core.Indicator;
import org.ta4j.core.indicators.CachedIndicator;
import org.ta4j.core.num.Num;

import java.time.Instant;

/**
 * Adapts an indicator from a higher-timeframe series so it can be used on the
 * base series.
 */
public class MultiTimeframeIndicator extends CachedIndicator<Num> {

    private final Indicator<Num> higherIndicator;

    public MultiTimeframeIndicator(BarSeries baseSeries, Indicator<Num> higherIndicator) {
        super(baseSeries);
        this.higherIndicator = higherIndicator;
    }

    @Override
    protected Num calculate(int index) {
        var baseBar = getBarSeries().getBar(index);
        Instant endTime = baseBar.getEndTime();
        int mappedIndex = mapToHigherIndex(endTime);
        return higherIndicator.getValue(mappedIndex);
    }

    private int mapToHigherIndex(Instant time) {
        BarSeries higherSeries = higherIndicator.getBarSeries();
        int begin = higherSeries.getBeginIndex();
        int end = higherSeries.getEndIndex();
        if (begin < 0 || end < begin) {
            return 0;
        }

        Instant earliest = higherSeries.getBar(begin).getEndTime();
        if (time.isBefore(earliest)) {
            return begin;
        }

        Instant latest = higherSeries.getBar(end).getEndTime();
        if (time.isAfter(latest)) {
            return end;
        }

        int result = begin;
        while (begin <= end) {
            int mid = (begin + end) >>> 1;
            Instant midTime = higherSeries.getBar(mid).getEndTime();
            if (midTime.isAfter(time)) {
                end = mid - 1;
            } else {
                result = mid;
                begin = mid + 1;
            }
        }
        return result;
    }

    @Override
    public int getCountOfUnstableBars() {
        return higherIndicator.getCountOfUnstableBars();
    }
}
