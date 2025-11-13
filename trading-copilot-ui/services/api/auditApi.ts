import type { GuardrailAuditEventRequest, GuardrailAuditEventResponse } from '../../types';
import type { ApiClient } from '../apiClient';
import { API_ENDPOINTS } from './endpoints';

export interface AuditApi {
    recordGuardrailEvent(payload: GuardrailAuditEventRequest): Promise<GuardrailAuditEventResponse>;
}

const buildFallbackResponse = (): GuardrailAuditEventResponse => ({
    eventId: `stub-${Date.now()}`,
    accepted: true,
});

export const createAuditApi = (client: ApiClient): AuditApi => ({
    recordGuardrailEvent(payload) {
        return client.post<GuardrailAuditEventResponse, GuardrailAuditEventRequest>(
            API_ENDPOINTS.guardrailAudit,
            payload,
            {
                fallback: () => buildFallbackResponse(),
            },
        );
    },
});
