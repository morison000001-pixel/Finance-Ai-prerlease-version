import { PsychologyInsightsData, TechnicalDashboardData, TimeSeriesDataPoint } from '../types';

const HOURS = 60 * 60 * 1000;
const DAYS = 24 * HOURS;

type DashboardTimeframe = '1H' | '4H' | '1D' | '1W';

const TIMEFRAME_CONFIG: Record<DashboardTimeframe, { interval: number; length: number; amplitude: number }> = {
    '1H': { interval: HOURS, length: 100, amplitude: 75 },
    '4H': { interval: 4 * HOURS, length: 90, amplitude: 95 },
    '1D': { interval: DAYS, length: 120, amplitude: 120 },
    '1W': { interval: 7 * DAYS, length: 104, amplitude: 150 },
};

const buildTimeSeries = (length: number, start: number, interval: number, base: number, amplitude: number, phase = 0): TimeSeriesDataPoint[] => {
    return Array.from({ length }, (_, index) => {
        const timestamp = start + index * interval;
        const variation = Math.sin((index + phase) / 5) * amplitude + Math.cos((index + phase) / 11) * amplitude * 0.4;
        return {
            timestamp,
            value: Number((base + variation).toFixed(2)),
        };
    });
};

export const buildTechnicalDashboardMock = (timeframe: DashboardTimeframe = '1H', seed = Date.now()): TechnicalDashboardData => {
    const { interval, length, amplitude } = TIMEFRAME_CONFIG[timeframe];
    const startTimestamp = seed - (length - 1) * interval;
    const priceData = buildTimeSeries(length, startTimestamp, interval, 3500, amplitude);

    const taSweep = priceData.map((point, index) => ({
        timestamp: point.timestamp,
        value: Number((point.value * (1 + Math.sin(index / 12) * 0.015)).toFixed(2)),
    }));

    const psychologyLayer = priceData.map((point, index) => ({
        timestamp: point.timestamp,
        value: Number((point.value * (1 + Math.cos(index / 10) * 0.02)).toFixed(2)),
    }));

    const fusionLayer = priceData.map((point, index) => ({
        timestamp: point.timestamp,
        value: Number((point.value * (1 + Math.sin(index / 9) * 0.008)).toFixed(2)),
    }));

    return {
        assetName: 'ETH/USDT',
        priceData,
        signals: [
            { name: 'TA Sweep', type: 'TA', data: taSweep },
            { name: 'Psychology', type: 'Psychology', data: psychologyLayer },
            { name: 'Fusion', type: 'Fusion', data: fusionLayer },
        ],
        guardrailEvents: [
            { timestamp: priceData[20].timestamp, description: 'High volatility warning' },
            { timestamp: priceData[55].timestamp, description: 'Bias surge detected - review psychology plan' },
            { timestamp: priceData[80].timestamp, description: 'Cooldown override activated' },
        ],
    };
};

export const buildPsychologyInsightsMock = (seed = Date.now()): PsychologyInsightsData => {
    const latest = seed - 29 * DAYS;
    let score = 65;

    const scoreHistory = Array.from({ length: 30 }, (_, index) => {
        const timestamp = latest + index * DAYS;
        const drift = Math.round(Math.sin((index + 1) / 3) * 6);
        score = Math.max(0, Math.min(100, score + drift));
        return {
            timestamp,
            value: score,
        };
    });

    const decisionLog = scoreHistory.map((point, index) => ({
        timestamp: point.timestamp,
        decision: `تصمیم معاملاتی شماره ${index + 1}`,
        scoreChange: index === 0 ? scoreHistory[index].value - 65 : scoreHistory[index].value - scoreHistory[index - 1].value,
    })).reverse();

    return {
        scoreHistory,
        decisionLog,
    };
};
