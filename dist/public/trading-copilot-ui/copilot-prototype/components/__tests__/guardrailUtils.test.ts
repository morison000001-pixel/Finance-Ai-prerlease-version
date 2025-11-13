import { afterEach, describe, expect, it, vi } from 'vitest';
import {
    describeGuardrailEvent,
    summarizeGuardrailPayload,
    formatGuardrailEventTimestamp,
    getGuardrailEventEpoch,
} from '../guardrailUtils';
import type { GuardrailAuditEventType } from '../../types';

const DEFAULT_COPY = {
    title: 'رویداد Guardrail ثبت شد.',
    detail: 'برای جزئیات بیشتر به Payload مراجعه کنید.',
};

describe('guardrailUtils', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    describe('describeGuardrailEvent', () => {
        it('returns known copy for registered event types', () => {
            expect(describeGuardrailEvent('override_failed')).toEqual({
                title: 'درخواست Override ناموفق بود.',
                detail: 'سیستم قادر به ثبت Override نبود یا رد شد.',
            });
        });

        it('falls back to default copy for unknown types', () => {
            expect(describeGuardrailEvent('unknown_event' as GuardrailAuditEventType)).toEqual(DEFAULT_COPY);
        });
    });

    describe('summarizeGuardrailPayload', () => {
        it('returns null when payload is missing or empty', () => {
            expect(summarizeGuardrailPayload(undefined)).toBeNull();
            expect(summarizeGuardrailPayload({})).toBeNull();
        });

        it('renders joined key/value pairs for defined entries', () => {
            expect(
                summarizeGuardrailPayload({
                    acknowledged: true,
                    reason: 'policy_ack',
                    ignored: undefined,
                    skipped: null,
                }),
            ).toBe('acknowledged: true • reason: policy_ack');
        });
    });

    describe('formatGuardrailEventTimestamp', () => {
        it('returns placeholder when timestamp is not provided', () => {
            expect(formatGuardrailEventTimestamp()).toBe('نامشخص');
        });

        it('formats dates using the fa-IR locale options', () => {
            const spy = vi.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('۱۳۸۰/۰۱/۰۱، ۱۲:۰۰');
            const result = formatGuardrailEventTimestamp('2024-06-01T12:00:00Z');
            expect(result).toBe('۱۳۸۰/۰۱/۰۱، ۱۲:۰۰');
            expect(spy).toHaveBeenCalledWith('fa-IR', { dateStyle: 'short', timeStyle: 'short' });
        });

        it('falls back to the raw value when formatting fails', () => {
            vi.spyOn(Date.prototype, 'toLocaleString').mockImplementation(() => {
                throw new Error('format failure');
            });
            const result = formatGuardrailEventTimestamp('invalid-date');
            expect(result).toBe('invalid-date');
        });
    });

    describe('getGuardrailEventEpoch', () => {
        it('prefers eventTimestamp when available', () => {
            const timestamp = '2024-01-01T00:00:00Z';
            expect(
                getGuardrailEventEpoch({
                    eventTimestamp: timestamp,
                    receivedAt: '2023-12-31T23:00:00Z',
                }),
            ).toBe(Date.parse(timestamp));
        });

        it('uses receivedAt when eventTimestamp is missing', () => {
            const received = '2024-02-03T10:15:30Z';
            expect(getGuardrailEventEpoch({ eventTimestamp: undefined, receivedAt: received })).toBe(Date.parse(received));
        });

        it('returns 0 when no timestamps are provided or parsing fails', () => {
            expect(getGuardrailEventEpoch({ eventTimestamp: undefined, receivedAt: undefined })).toBe(0);
            expect(getGuardrailEventEpoch({ eventTimestamp: 'invalid', receivedAt: undefined })).toBe(0);
        });
    });
});
