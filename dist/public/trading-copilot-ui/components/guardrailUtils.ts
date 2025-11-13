import type { GuardrailAuditEvent, GuardrailAuditEventType } from '../types';

const DEFAULT_EVENT_COPY = {
    title: 'Guardrail event recorded.',
    detail: 'Review the payload for additional context.',
};

const EVENT_COPY: Record<GuardrailAuditEventType, { title: string; detail: string }> = {
    signal_disclaimer_acknowledged: {
        title: 'Signal disclaimer acknowledged.',
        detail: 'The user confirmed the trading signal disclaimer.',
    },
    signal_disclaimer_revoked: {
        title: 'Signal disclaimer revoked.',
        detail: 'The previously recorded disclaimer acknowledgement was revoked.',
    },
    guardrail_acknowledged: {
        title: 'Guardrail acknowledgement recorded.',
        detail: 'Guardrail requirements were confirmed by the operator.',
    },
    guardrail_acknowledgement_revoked: {
        title: 'Guardrail acknowledgement revoked.',
        detail: 'Guardrail limits now require a fresh acknowledgement.',
    },
    override_requested: {
        title: 'Override request submitted.',
        detail: 'Manual review has been requested to leave cooldown.',
    },
    override_failed: {
        title: 'Override request failed.',
        detail: 'The system rejected or failed to log the override.',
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
    return entries.join(' | ');
};

export const formatGuardrailEventTimestamp = (raw?: string): string => {
    if (!raw) {
        return 'Unknown';
    }
    try {
        return new Date(raw).toLocaleString('en-US', {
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
