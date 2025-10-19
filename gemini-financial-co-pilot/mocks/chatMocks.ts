import { BotResponseData, Conversation, PlanStatus, Sender } from '../types';
import { buildDownloadArtifacts } from './artifacts';

export const mockBotResponse: BotResponseData = {
    planStatus: PlanStatus.Success,
    planSummary: {
        symbol: 'ETH/USDT',
        timeframe: '1H',
        strategy: 'Mean Reversion',
        outputs: ['Entry at $3,500'],
    },
    psychologyAI: {
        score: 65,
        level: 'محتاط',
        biases: ['Anchoring'],
        recommendations: ['Re-evaluate initial assumptions.'],
        cooldown: '4 ساعت',
    },
    marketAI: {
        marketPulse: 'Neutral',
        taSweep: 'MA50 crossing MA200',
        forecast: 'Range-bound movement expected',
        notes: 'Low volume currently.',
    },
    fusionSignal: {
        score: 72,
        posture: 'Neutral',
        confidence: 80,
    },
    downloads: buildDownloadArtifacts('ETH/USDT'),
    metrics: {
        title: 'Profitability Score',
        value: '+2.5%',
        trend: [20, 30, 25, 45, 50, 75, 70],
    },
};

export const cloneBotResponse = (): BotResponseData =>
    JSON.parse(JSON.stringify(mockBotResponse)) as BotResponseData;

export const getInitialConversations = (): Conversation[] => {
    const timestamp = Date.now();
    return [
        {
            id: '1',
            title: 'تحلیل اتریوم',
            messages: [
                {
                    id: '1-1',
                    sender: Sender.User,
                    text: 'یک تحلیل روی اتریوم انجام بده.',
                    timestamp: timestamp - 10050,
                },
                {
                    id: '1-2',
                    sender: Sender.Bot,
                    text: 'تحلیل اتریوم با استراتژی بازگشت به میانگین آماده است.',
                    data: cloneBotResponse(),
                    timestamp: timestamp - 10000,
                    isProcessing: false,
                },
            ],
            timestamp: timestamp - 10000,
            isPinned: true,
        },
        {
            id: '2',
            title: 'استراتژی مومنتوم برای بیت‌کوین',
            messages: [
                {
                    id: '2-1',
                    sender: Sender.User,
                    text: 'استراتژی مومنتوم برای بیت‌کوین چطور است؟',
                    timestamp: timestamp - 5000,
                },
            ],
            timestamp: timestamp - 5000,
            isPinned: false,
        },
    ];
};
