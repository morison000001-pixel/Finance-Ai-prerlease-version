import type {
    ChatCompletionRequest,
    ChatCompletionResponse,
} from '../../types';
import type { ApiClient } from '../apiClient';
import { API_ENDPOINTS } from './endpoints';

export interface ChatApi {
    createCompletion(payload: ChatCompletionRequest): Promise<ChatCompletionResponse>;
}

export const createChatApi = (client: ApiClient): ChatApi => ({
    async createCompletion(payload) {
        const response = await client.post<ChatCompletionResponse, ChatCompletionRequest>(
            API_ENDPOINTS.chatCompletion,
            payload,
            {
                fallback: () => ({
                    requestId: `stub-${Date.now()}`,
                    provider: payload.provider,
                    message: 'اتصال به سرویس بک‌اند برقرار نشد؛ پاسخ آزمایشی برگردانده شد.',
                    latencyMs: 0,
                }),
            },
        );

        return response;
    },
});
