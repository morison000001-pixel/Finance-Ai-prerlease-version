import { cloneBotResponse } from '../mocks/chatMocks';
import {
    Message,
    ChatProviderMode,
    BotResponseData,
    Sender,
    ChatCompletionRequest,
    ChatComplianceInfo,
} from '../types';
import type { ChatApi } from './api/chatApi';

export interface ChatCompletion {
    text: string;
    data?: BotResponseData;
    provider: ChatProviderMode;
    latencyMs?: number;
    warnings?: string[];
    errors?: string[];
    compliance?: ChatComplianceInfo;
    cached?: boolean;
}

export interface ChatCompletionProvider {
    id: ChatProviderMode;
    name: string;
    description: string;
    generateReply(history: Message[], options?: ChatGenerationOptions): Promise<ChatCompletion>;
}

export interface ChatGenerationOptions {
    conversationId?: string;
    dryRun?: boolean;
    overrideCooldown?: boolean;
    persona?: string;
    tone?: string;
    followUpOptIn?: boolean;
    acceptDisclaimer?: boolean;
}

const buildDefaultAcknowledgement = (history: Message[]): string => {
    const lastUserMessage = [...history].reverse().find((msg) => msg.sender === Sender.User);
    return lastUserMessage
    ? `Request "${lastUserMessage.text}" received; initial analysis ready.`
    : 'Your request has been processed.';
};

export const createMockChatProvider = (): ChatCompletionProvider => ({
    id: 'mock',
    name: 'Mock Provider',
    description: 'Fixed response with mock data for testing',
    async generateReply(history: Message[], _options: ChatGenerationOptions = {}): Promise<ChatCompletion> {
        return {
            text: buildDefaultAcknowledgement(history),
            data: cloneBotResponse(),
            provider: 'mock',
        };
    },
});

export const createLLMChatProvider = (
    llmResponder: (history: Message[]) => Promise<string>,
): ChatCompletionProvider => ({
    id: 'llm',
    name: 'LLM Provider',
    description: 'Direct connection to LLM with mock structured output',
    async generateReply(history: Message[], _options: ChatGenerationOptions = {}): Promise<ChatCompletion> {
        const text = await llmResponder(history);
        return {
            text,
            data: cloneBotResponse(),
            provider: 'llm',
        };
    },
});

export const createBackendChatProvider = (chatApi: ChatApi): ChatCompletionProvider => ({
    id: 'backend',
    name: 'Backend API',
    description: 'REST service connected to orchestrator backend',
    async generateReply(history: Message[], options: ChatGenerationOptions = {}): Promise<ChatCompletion> {
        const conversationId = options.conversationId ?? `tmp-${Date.now()}`;
        const lastUserMessage = [...history].reverse().find((msg) => msg.sender === Sender.User);
        if (!lastUserMessage) {
            throw new Error('No user message found to send to backend provider.');
        }

        const isDryRun = options.dryRun ?? true;

        const payload: ChatCompletionRequest = {
            conversationId,
            provider: 'backend',
            message: lastUserMessage.text,
            dryRun: isDryRun,
            execute: !isDryRun,
            overrideCooldown: options.overrideCooldown,
            persona: options.persona,
            tone: options.tone,
            followUpOptIn: options.followUpOptIn,
            acceptDisclaimer: options.acceptDisclaimer,
        };

        const response = await chatApi.createCompletion(payload);
        return {
            text: response.message,
            data: response.data,
            provider: response.provider,
            latencyMs: response.latencyMs,
            warnings: response.warnings,
            errors: response.errors,
            compliance: response.compliance,
            cached: response.cached,
        };
    },
});
