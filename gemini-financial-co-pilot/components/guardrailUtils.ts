import type { GuardrailAuditEvent, GuardrailAuditEventType } from '../types';

const DEFAULT_EVENT_COPY = {
    title: 'رویداد Guardrail ثبت شد.',
    detail: 'برای جزئیات بیشتر به Payload مراجعه کنید.',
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

export const describeGuardrailEvent = (eventType: GuardrailAuditEventType) => EVENT_COPY[eventType] ?? DEFAULT_EVENT_COPY;

export const summarizeGuardrailPayload = (payload: Record<string, unknown> | undefined): string | null => {
    if (!payload || typeof payload !== 'object') {
        return null;
    }
    const entries = Object.entries(payload)
        .filter(([, value]) => value !== undefined && value !== null)
        .map(([key, value]) => `${key}: ${String(value)}`);
    if (entries.length === 0) {
        return null;
    }
    return entries.join(' • ');
};

export const formatGuardrailEventTimestamp = (raw?: string): string => {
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

type GuardrailTimestampSource = Partial<Pick<GuardrailAuditEvent, 'eventTimestamp' | 'receivedAt'>>;

export const getGuardrailEventEpoch = (event: GuardrailTimestampSource): number => {
    const raw = event.eventTimestamp ?? event.receivedAt;
    if (!raw) {
        return 0;
    }
    const parsed = Date.parse(raw);
    return Number.isNaN(parsed) ? 0 : parsed;
};
