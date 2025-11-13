import { PlanStatus, type GuardrailAuditEvent } from '../types';

export const GUARDRAIL_STORAGE_KEY = 'finance-copilot.guardrail-state';

export interface StoredGuardrailState {
    guardrailAcknowledged: boolean;
    signalDisclaimer: {
        text?: string;
        required: boolean;
        acknowledged: boolean;
    };
    planStatus?: PlanStatus;
    cooldownActive?: boolean;
    updatedAt: number;
    history?: GuardrailAuditEvent[];
    historyFetchedAt?: number;
}

export type GuardrailStateMap = Record<string, StoredGuardrailState>;

const buildDefaultState = (): StoredGuardrailState => ({
    guardrailAcknowledged: false,
    signalDisclaimer: {
        text: undefined,
        required: false,
        acknowledged: false,
    },
    planStatus: undefined,
    cooldownActive: undefined,
    updatedAt: Date.now(),
    history: [],
    historyFetchedAt: 0,
});

export const readGuardrailStateMap = (): GuardrailStateMap => {
    if (typeof window === 'undefined') {
        return {};
    }
    try {
        const raw = window.localStorage.getItem(GUARDRAIL_STORAGE_KEY);
        if (!raw) {
            return {};
        }
        const parsed = JSON.parse(raw) as GuardrailStateMap;
        return parsed ?? {};
    } catch (error) {
        console.warn('Failed to parse guardrail state from storage', error);
        return {};
    }
};

export const writeGuardrailStateMap = (state: GuardrailStateMap): void => {
    if (typeof window === 'undefined') {
        return;
    }
    try {
        const payload = JSON.stringify(state);
        window.localStorage.setItem(GUARDRAIL_STORAGE_KEY, payload);
    } catch (error) {
        console.warn('Failed to persist guardrail state map', error);
    }
};

export const mergeGuardrailState = (
    previous: StoredGuardrailState | undefined,
    updates: Partial<StoredGuardrailState>,
): StoredGuardrailState => {
    const base = previous ?? buildDefaultState();
    return {
        guardrailAcknowledged: updates.guardrailAcknowledged ?? base.guardrailAcknowledged,
        signalDisclaimer: {
            text: updates.signalDisclaimer?.text ?? base.signalDisclaimer.text,
            required: updates.signalDisclaimer?.required ?? base.signalDisclaimer.required,
            acknowledged: updates.signalDisclaimer?.acknowledged ?? base.signalDisclaimer.acknowledged,
        },
        planStatus: updates.planStatus ?? base.planStatus,
        cooldownActive: updates.cooldownActive ?? base.cooldownActive,
        updatedAt: Date.now(),
        history: updates.history ? [...updates.history] : base.history ? [...base.history] : [],
        historyFetchedAt: updates.historyFetchedAt ?? base.historyFetchedAt,
    };
};
