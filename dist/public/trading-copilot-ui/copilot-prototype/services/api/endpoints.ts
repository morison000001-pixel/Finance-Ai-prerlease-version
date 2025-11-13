export const API_ENDPOINTS = {
    chatCompletion: '/v1/chat',
    guardrailAcknowledge: '/guardrail/acknowledge',
    guardrailOverride: '/guardrail/override',
    guardrailStatus: '/guardrail/status',
    guardrailHistory: '/guardrail/history',
    guardrailAudit: '/audit/guardrail-event',
    indicatorExplorer: '/orchestrator/indicators/explore',
} as const;

export type ApiEndpointKey = keyof typeof API_ENDPOINTS;
