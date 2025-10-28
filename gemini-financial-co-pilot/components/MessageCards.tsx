import { Suspense, lazy, type FC, useMemo } from 'react';
import { PlanStatus, type BotResponseData, type GuardrailAuditEvent } from '../types';
import { GuardrailCard } from './cards/GuardrailCard';
import { PlanStatusDisplay } from './common/PlanStatusDisplay';

const MetricsCard = lazy(async () => {
    const module = await import('./cards/MetricsCard');
    return { default: module.MetricsCard };
});

const PlanSummaryCard = lazy(async () => {
    const module = await import('./cards/PlanSummaryCard');
    return { default: module.PlanSummaryCard };
});

const PsychologyAICard = lazy(async () => {
    const module = await import('./cards/PsychologyAICard');
    return { default: module.PsychologyAICard };
});

const MarketAICard = lazy(async () => {
    const module = await import('./cards/MarketAICard');
    return { default: module.MarketAICard };
});

const FusionSignalCard = lazy(async () => {
    const module = await import('./cards/FusionSignalCard');
    return { default: module.FusionSignalCard };
});

const DownloadCard = lazy(async () => {
    const module = await import('./cards/DownloadCard');
    return { default: module.DownloadCard };
});

interface MessageCardsProps {
    data: BotResponseData;
    messageTimestamp: number;
    currentPlanStatus: PlanStatus;
    cooldownActive: boolean;
    guardrailAcknowledged: boolean;
    overrideRequested: boolean;
    isDryRun: boolean;
    guardrailHistory: GuardrailAuditEvent[];
    historyFetchedAt: number | null;
    isHistoryLoading: boolean;
    historyError: string | null;
    onAcknowledgeChange: (value: boolean) => void;
    onRequestOverride: () => void;
    onRefreshHistory: () => void;
}

const buildStatusForCard = (
    dataStatus: PlanStatus | undefined,
    fallbackStatus: PlanStatus,
): PlanStatus => dataStatus ?? fallbackStatus;

const buildCooldownFlag = (
    currentCooldown: boolean,
    statusForCard: PlanStatus,
): boolean => currentCooldown || statusForCard === PlanStatus.Cooldown;

const formatTimestamp = (timestamp: number): string => {
    try {
        return new Date(timestamp).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' });
    } catch (error) {
        console.warn('Failed to format message timestamp', error);
        return '';
    }
};

const CardSkeleton: FC<{ label: string }> = ({ label }) => (
    <div className="h-full animate-pulse rounded-lg border border-gray-200 bg-gray-100 p-4 text-xs text-gray-500 dark:border-gray-700 dark:bg-gray-800/60 dark:text-gray-300">
        {label}
    </div>
);

const MessageCards: FC<MessageCardsProps> = ({
    data,
    messageTimestamp,
    currentPlanStatus,
    cooldownActive,
    guardrailAcknowledged,
    overrideRequested,
    isDryRun,
    guardrailHistory,
    historyFetchedAt,
    isHistoryLoading,
    historyError,
    onAcknowledgeChange,
    onRequestOverride,
    onRefreshHistory,
}) => {
    if (!data) {
        return null;
    }

    const statusForCard = buildStatusForCard(data.planStatus, currentPlanStatus);
    const isCooldownShown = buildCooldownFlag(cooldownActive, statusForCard);
    const hasPlanStatus = Boolean(data.planStatus && data.planStatus !== PlanStatus.Idle);
    const hasDownloads = Array.isArray(data.downloads) && data.downloads.length > 0;
    const downloadLabel = useMemo(() => (hasDownloads ? 'در حال بارگذاری فایل‌ها…' : ''), [hasDownloads]);

    return (
        <>
            <div className="text-left rtl:text-right text-xs text-gray-500 dark:text-gray-400 flex items-center justify-between">
                <span>آخرین آپدیت: {formatTimestamp(messageTimestamp)}</span>
                {hasPlanStatus && data.planStatus && <PlanStatusDisplay status={data.planStatus} />}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-left rtl:text-right">
                {data.metrics && (
                    <Suspense fallback={<CardSkeleton label="در حال بارگذاری شاخص‌ها…" />}>
                        <MetricsCard data={data.metrics} />
                    </Suspense>
                )}
                {data.planSummary && (
                    <Suspense fallback={<CardSkeleton label="در حال بارگذاری خلاصه پلن…" />}>
                        <PlanSummaryCard data={data.planSummary} />
                    </Suspense>
                )}
                {data.psychologyAI && (
                    <Suspense fallback={<CardSkeleton label="در حال بارگذاری تحلیل روانشناسی…" />}>
                        <PsychologyAICard data={data.psychologyAI} />
                    </Suspense>
                )}
                {data.marketAI && (
                    <Suspense fallback={<CardSkeleton label="در حال بارگذاری تحلیل بازار…" />}>
                        <MarketAICard data={data.marketAI} />
                    </Suspense>
                )}
                {data.fusionSignal && (
                    <Suspense fallback={<CardSkeleton label="در حال بارگذاری سیگنال ترکیبی…" />}>
                        <FusionSignalCard data={data.fusionSignal} />
                    </Suspense>
                )}
                {hasDownloads && (
                    <Suspense fallback={<CardSkeleton label={downloadLabel || 'در حال بارگذاری فایل‌ها…'} />}>
                        <DownloadCard files={data.downloads!} />
                    </Suspense>
                )}
                <div className="md:col-span-2">
                    <GuardrailCard
                        status={statusForCard}
                        acknowledged={guardrailAcknowledged}
                        cooldownActive={isCooldownShown}
                        overrideRequested={overrideRequested}
                        disableOverride={!guardrailAcknowledged || isDryRun}
                        history={guardrailHistory}
                        historyFetchedAt={historyFetchedAt}
                        isHistoryLoading={isHistoryLoading}
                        historyError={historyError}
                        onAcknowledgeChange={onAcknowledgeChange}
                        onRequestOverride={onRequestOverride}
                        onRefreshHistory={onRefreshHistory}
                    />
                </div>
            </div>
        </>
    );
};

export default MessageCards;
