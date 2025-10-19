export const API_ENDPOINTS = {
    chatCompletion: '/v1/chat',
    guardrailAcknowledge: '/guardrail/acknowledge',
    guardrailOverride: '/guardrail/override',
    guardrailStatus: '/guardrail/status',
} as const;

export type ApiEndpointKey = keyof typeof API_ENDPOINTS;
