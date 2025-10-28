import { type ChangeEvent, type FC, useMemo } from 'react';
import { Card } from './Card';
import { AlertTriangleIcon } from '../icons';
import { PlanStatus, type GuardrailAuditEvent, type GuardrailAuditEventType } from '../../types';
import { PlanStatusDisplay } from '../common/PlanStatusDisplay';

interface GuardrailCardProps {
    status: PlanStatus;
    acknowledged: boolean;
    cooldownActive: boolean;
    overrideRequested: boolean;
    disableOverride: boolean;
    history: GuardrailAuditEvent[];
    historyFetchedAt: number | null;
    isHistoryLoading: boolean;
    historyError: string | null;
    onAcknowledgeChange: (value: boolean) => void;
    onRequestOverride: () => void;
    onRefreshHistory: () => void;
}

const STATUS_COPY: Record<PlanStatus, { headline: string; detail: string }> = {
    [PlanStatus.InProgress]: {
        headline: 'پلن در جریان است، مراقب حدها باشید.',
        detail: 'تا زمان اتمام پلن، تغییری در Guardrail اعمال نکنید مگر ضرورت دارد.',
    },
    [PlanStatus.Success]: {
        headline: 'Guardrail رعایت شده است.',
        detail: 'محدودیت‌ها در این پلن به تایید رسیده‌اند؛ همچنان نظارت ادامه دارد.',
    },
    [PlanStatus.Error]: {
        headline: 'هشدار: خطا در اجرای Guardrail.',
        detail: 'پلن متوقف شد. ابتدا ریسک‌ها را بررسی سپس اقدام اصلاحی انجام دهید.',
    },
    [PlanStatus.Warning]: {
        headline: 'نیاز به تایید دستی وجود دارد.',
        detail: 'یک یا چند محدودیت شکسته شده است؛ تا تایید نشود پلن جدید آغاز نمی‌شود.',
    },
    [PlanStatus.Cooldown]: {
        headline: 'کول‌داون فعال شده است.',
        detail: 'برای شروع مجدد باید تأیید ریسک انجام شود یا Override ثبت گردد.',
    },
    [PlanStatus.Idle]: {
        headline: 'Guardrail در حالت آماده‌باش است.',
        detail: 'قبل از اجرای پلن، تاییدیه ریسک را بررسی کنید.',
    },
};

const EVENT_COPY: Record<GuardrailAuditEventType, { title: string; detail: string }> = {
    signal_disclaimer_acknowledged: {
        title: 'تایید مفاد سیگنال ثبت شد.',
        detail: 'کاربر مفاد سیگنال را تایید کرده است.',
    },
    signal_disclaimer_revoked: {
        title: 'تایید مفاد سیگنال لغو شد.',
        detail: 'تاییدیه اعلام شده لغو شده است.',
    },
    guardrail_acknowledged: {
        title: 'تایید Guardrail ثبت شد.',
        detail: 'تاییدیه الزامات Guardrail انجام شد.',
    },
    guardrail_acknowledgement_revoked: {
        title: 'تایید Guardrail لغو شد.',
        detail: 'Guardrail بدون تایید باقی مانده است.',
    },
    override_requested: {
        title: 'درخواست Override ارسال شد.',
        detail: 'درخواست بررسی دستی برای خروج از کول‌داون ثبت شده است.',
    },
    override_failed: {
        title: 'درخواست Override ناموفق بود.',
        detail: 'سیستم قادر به ثبت Override نبود یا رد شد.',
    },
};

const buildEventCopy = (eventType: GuardrailAuditEventType) =>
    EVENT_COPY[eventType] ?? {
        title: 'رویداد Guardrail ثبت شد.',
        detail: 'برای جزئیات بیشتر به Payload مراجعه کنید.',
    };

const parseTimestamp = (value?: string): number => {
    if (!value) {
        return 0;
    }
    const parsed = Date.parse(value);
    return Number.isNaN(parsed) ? 0 : parsed;
};

const formatHistoryTimestamp = (raw?: string): string => {
    if (!raw) {
        return 'نامشخص';
    }
    try {
        return new Date(raw).toLocaleString('fa-IR', {
            dateStyle: 'short',
            timeStyle: 'short',
        });
    } catch (error) {
        console.warn('Failed to format guardrail event timestamp', error);
        return raw;
    }
};

const formatLastFetchedAt = (timestamp: number | null): string | null => {
    if (!timestamp) {
        return null;
    }
    try {
        return new Date(timestamp).toLocaleTimeString('fa-IR', {
            hour: '2-digit',
            minute: '2-digit',
        });
    } catch (error) {
        console.warn('Failed to format guardrail history fetched timestamp', error);
        return null;
    }
};

const summarizePayload = (payload: Record<string, unknown> | undefined): string | null => {
    if (!payload || typeof payload !== 'object') {
        return null;
    }
    const entries = Object.entries(payload)
        .filter(([_, value]) => value !== undefined && value !== null)
        .map(([key, value]) => `${key}: ${String(value)}`);
    if (entries.length === 0) {
        return null;
    }
    return entries.join(' • ');
};

export const GuardrailCard: FC<GuardrailCardProps> = ({
    status,
    acknowledged,
    cooldownActive,
    overrideRequested,
    disableOverride,
    history,
    historyFetchedAt,
    isHistoryLoading,
    historyError,
    onAcknowledgeChange,
    onRequestOverride,
    onRefreshHistory,
}) => {
    const copy = useMemo(() => STATUS_COPY[status] ?? STATUS_COPY[PlanStatus.Idle], [status]);
    const sortedHistory = useMemo(() => {
        if (!Array.isArray(history) || history.length === 0) {
            return [] as GuardrailAuditEvent[];
        }
        return [...history].sort((first, second) => {
            const firstTime = parseTimestamp(first.eventTimestamp ?? first.receivedAt);
            const secondTime = parseTimestamp(second.eventTimestamp ?? second.receivedAt);
            return secondTime - firstTime;
        });
    }, [history]);
    const lastFetchedLabel = useMemo(() => formatLastFetchedAt(historyFetchedAt), [historyFetchedAt]);

    const handleToggle = (event: ChangeEvent<HTMLInputElement>) => {
        onAcknowledgeChange(event.target.checked);
    };

    return (
        <Card
            title="ناحیه یادآوری Guardrail/Compliance"
            icon={<AlertTriangleIcon className="w-5 h-5 text-amber-500" />}
            className="bg-amber-50 dark:bg-amber-900/50 border-amber-200 dark:border-amber-800"
        >
            <div className="flex items-start justify-between gap-3">
                <div>
                    <p className="text-sm font-semibold text-amber-900 dark:text-amber-100">{copy.headline}</p>
                    <p className="mt-1 text-xs text-amber-800/80 dark:text-amber-100/70">{copy.detail}</p>
                </div>
                {status !== PlanStatus.Idle && <PlanStatusDisplay status={status} />}
            </div>

            <div className="mt-4 space-y-3 text-sm">
                <label className="flex items-center justify-between gap-3">
                    <span className="text-amber-900 dark:text-amber-100">تأییدیه ریسک</span>
                    <input
                        type="checkbox"
                        checked={acknowledged}
                        onChange={handleToggle}
                        className="rounded text-indigo-600 focus:ring-indigo-500"
                    />
                </label>
                <div className="text-xs text-amber-900/80 dark:text-amber-100/70">
                    {acknowledged
                        ? 'تأیید ثبت شد؛ می‌توانید در صورت نیاز Override ارسال کنید.'
                        : 'بدون تأییدیه، اجرای پلن بعدی یا Override مسدود است.'}
                </div>
                <button
                    onClick={onRequestOverride}
                    disabled={disableOverride || overrideRequested}
                    className={`w-full text-xs px-3 py-2 rounded-md font-semibold transition-colors ${
                        disableOverride || overrideRequested
                            ? 'bg-red-200 text-red-700 cursor-not-allowed dark:bg-red-900/40'
                            : 'bg-red-500 hover:bg-red-600 text-white'
                    }`}
                >
                    {overrideRequested ? 'Override ثبت شد' : 'Override Cooldown'}
                </button>
                {cooldownActive && !overrideRequested && (
                    <p className="text-xs text-amber-900/70 dark:text-amber-200/80">
                        کول‌داون فعال است؛ برای ادامه باید تایید یا Override انجام شود.
                    </p>
                )}
            </div>

            <div className="mt-5 border-t border-amber-200/70 pt-4 text-xs dark:border-amber-800/70">
                <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-semibold text-amber-900 dark:text-amber-100">تاریخچه رویدادها</p>
                    <div className="flex items-center gap-2 text-[0.65rem]">
                        {lastFetchedLabel && (
                            <span className="text-amber-800/70 dark:text-amber-200/80">به‌روزرسانی: {lastFetchedLabel}</span>
                        )}
                        <button
                            type="button"
                            onClick={onRefreshHistory}
                            disabled={isHistoryLoading}
                            className={`rounded-md border px-2 py-1 transition-colors ${
                                isHistoryLoading
                                    ? 'border-amber-200 text-amber-400 cursor-not-allowed dark:border-amber-800/60'
                                    : 'border-amber-300 text-amber-700 hover:bg-amber-100/70 dark:border-amber-700 dark:text-amber-200 dark:hover:bg-amber-900/40'
                            }`}
                        >
                            {isHistoryLoading ? 'در حال دریافت…' : 'تازه‌سازی'}
                        </button>
                    </div>
                </div>
                {historyError && (
                    <p className="mt-2 text-xs text-red-700 dark:text-red-300">بارگذاری تاریخچه ناموفق بود: {historyError}</p>
                )}
                {!historyError && sortedHistory.length === 0 && !isHistoryLoading && (
                    <p className="mt-3 text-amber-800/70 dark:text-amber-200/80">هنوز رویدادی ثبت نشده است.</p>
                )}
                {!historyError && sortedHistory.length > 0 && (
                    <ul className="mt-3 space-y-3">
                        {sortedHistory.slice(0, 10).map((event) => {
                            const eventCopy = buildEventCopy(event.eventType);
                            const payloadSummary = summarizePayload(event.payload);
                            return (
                                <li
                                    key={event.eventId ?? `${event.eventType}-${event.eventTimestamp ?? event.receivedAt}`}
                                    className="rounded-md border border-amber-200 bg-white/70 p-3 shadow-sm dark:border-amber-800/60 dark:bg-amber-900/40"
                                >
                                    <div className="flex items-start justify-between gap-3">
                                        <div>
                                            <p className="font-semibold text-amber-900 dark:text-amber-100">{eventCopy.title}</p>
                                            <p className="mt-0.5 text-[0.7rem] text-amber-800/80 dark:text-amber-100/70">
                                                {eventCopy.detail}
                                            </p>
                                            {payloadSummary && (
                                                <p className="mt-1 text-[0.65rem] text-amber-800/70 dark:text-amber-200/70">
                                                    {payloadSummary}
                                                </p>
                                            )}
                                        </div>
                                        <span className="flex-shrink-0 text-[0.65rem] text-amber-700 dark:text-amber-200">
                                            {formatHistoryTimestamp(event.eventTimestamp ?? event.receivedAt)}
                                        </span>
                                    </div>
                                </li>
                            );
                        })}
                    </ul>
                )}
            </div>
        </Card>
    );
};
