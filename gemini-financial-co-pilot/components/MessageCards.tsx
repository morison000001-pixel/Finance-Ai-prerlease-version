import { type FC } from 'react';
import { PlanStatus, type BotResponseData, type GuardrailAuditEvent } from '../types';
import { GuardrailCard } from './cards/GuardrailCard';
import { MetricsCard } from './cards/MetricsCard';
import { PlanSummaryCard } from './cards/PlanSummaryCard';
import { PsychologyAICard } from './cards/PsychologyAICard';
import { MarketAICard } from './cards/MarketAICard';
import { FusionSignalCard } from './cards/FusionSignalCard';
import { DownloadCard } from './cards/DownloadCard';
import { PlanStatusDisplay } from './common/PlanStatusDisplay';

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

    return (
        <>
            <div className="text-left rtl:text-right text-xs text-gray-500 dark:text-gray-400 flex items-center justify-between">
                <span>آخرین آپدیت: {formatTimestamp(messageTimestamp)}</span>
                {hasPlanStatus && data.planStatus && <PlanStatusDisplay status={data.planStatus} />}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-left rtl:text-right">
                {data.metrics && <MetricsCard data={data.metrics} />}
                {data.planSummary && <PlanSummaryCard data={data.planSummary} />}
                {data.psychologyAI && <PsychologyAICard data={data.psychologyAI} />}
                {data.marketAI && <MarketAICard data={data.marketAI} />}
                {data.fusionSignal && <FusionSignalCard data={data.fusionSignal} />}
                {hasDownloads && <DownloadCard files={data.downloads!} />}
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
