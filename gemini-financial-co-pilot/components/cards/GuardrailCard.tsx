import { type ChangeEvent, type FC, useMemo } from 'react';
import { Card } from './Card';
import { AlertTriangleIcon } from '../icons';
import { PlanStatus } from '../../types';
import { PlanStatusDisplay } from '../common/PlanStatusDisplay';

interface GuardrailCardProps {
    status: PlanStatus;
    acknowledged: boolean;
    cooldownActive: boolean;
    overrideRequested: boolean;
    disableOverride: boolean;
    onAcknowledgeChange: (value: boolean) => void;
    onRequestOverride: () => void;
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

export const GuardrailCard: FC<GuardrailCardProps> = ({
    status,
    acknowledged,
    cooldownActive,
    overrideRequested,
    disableOverride,
    onAcknowledgeChange,
    onRequestOverride,
}) => {
    const copy = useMemo(() => STATUS_COPY[status] ?? STATUS_COPY[PlanStatus.Idle], [status]);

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
        </Card>
    );
};
