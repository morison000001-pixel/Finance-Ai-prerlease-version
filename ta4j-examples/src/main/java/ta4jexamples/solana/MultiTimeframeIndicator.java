package ta4jexamples.solana;

import org.ta4j.core.BarSeries;
import org.ta4j.core.Indicator;
import org.ta4j.core.indicators.CachedIndicator;
import org.ta4j.core.num.Num;

import java.time.Instant;

/**
 * Adapts an indicator from a higher-timeframe series so it can be used on the base series.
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
