import { PlanStatus, type GuardrailAuditHistoryResponse } from '../../types';
import type {
    GuardrailAcknowledgeRequest,
    GuardrailAcknowledgeResponse,
    GuardrailOverrideRequest,
    GuardrailOverrideResponse,
    GuardrailStatusResponse,
} from '../../types';
import type { ApiClient } from '../apiClient';
import { API_ENDPOINTS } from './endpoints';

export interface GuardrailApi {
    acknowledge(payload: GuardrailAcknowledgeRequest): Promise<GuardrailAcknowledgeResponse>;
    requestOverride(payload: GuardrailOverrideRequest): Promise<GuardrailOverrideResponse>;
    fetchStatus(conversationId: string): Promise<GuardrailStatusResponse>;
    fetchHistory(conversationId: string, limit?: number): Promise<GuardrailAuditHistoryResponse>;
}

const buildTimestamp = () => new Date().toISOString();

export const createGuardrailApi = (client: ApiClient): GuardrailApi => ({
    acknowledge(payload) {
        return client.post<GuardrailAcknowledgeResponse, GuardrailAcknowledgeRequest>(
            API_ENDPOINTS.guardrailAcknowledge,
            payload,
            {
                fallback: () => ({
                    conversationId: payload.conversationId,
                    acknowledged: payload.acknowledged,
                    acknowledgedAt: buildTimestamp(),
                }),
            },
        );
    },
    requestOverride(payload) {
        return client.post<GuardrailOverrideResponse, GuardrailOverrideRequest>(
            API_ENDPOINTS.guardrailOverride,
            payload,
            {
                fallback: () => ({
                    conversationId: payload.conversationId,
                    overrideId: `stub-${Date.now()}`,
                    status: 'pending',
                    submittedAt: buildTimestamp(),
                    eventId: `stub-${Date.now()}`,
                }),
            },
        );
    },
    fetchStatus(conversationId) {
        return client.get<GuardrailStatusResponse>(`${API_ENDPOINTS.guardrailStatus}?conversationId=${conversationId}`, {
            fallback: () => ({
                conversationId,
                status: PlanStatus.Idle,
                acknowledged: false,
                cooldownActive: false,
                lastUpdated: buildTimestamp(),
            }),
        });
    },
    fetchHistory(conversationId, limit = 50) {
        return client.get<GuardrailAuditHistoryResponse>(
            `${API_ENDPOINTS.guardrailHistory}?conversationId=${conversationId}&limit=${limit}`,
            {
                fallback: () => ({
                    conversationId,
                    events: [],
                }),
            },
        );
    },
});
