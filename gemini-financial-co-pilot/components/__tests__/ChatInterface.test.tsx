import { describe, it, expect, vi, beforeEach, beforeAll } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import React, { useMemo, useState } from 'react';
import { ChatInterface } from '../ChatInterface';
import { ChatContext } from '../../contexts/ChatContext';
import type { ChatCompletionProvider, ChatCompletion } from '../../services/chatProvider';
import { PlanStatus, type Conversation, type Message, type ChatProviderMode } from '../../types';

const guardrailApiMock = vi.hoisted(() => ({
    fetchStatus: vi.fn(),
    acknowledge: vi.fn(),
    requestOverride: vi.fn(),
}));

vi.mock('../../services/guardrailService', () => ({
    guardrailApi: guardrailApiMock,
}));

beforeAll(() => {
    Object.defineProperty(window.HTMLElement.prototype, 'scrollIntoView', {
        configurable: true,
        value: vi.fn(),
    });
});

interface ChatTestProviderProps {
    children: React.ReactNode;
    chatProvider: ChatCompletionProvider;
}

const ChatTestProvider: React.FC<ChatTestProviderProps> = ({ children, chatProvider }) => {
    const initialConversations: Conversation[] = useMemo(
        () => [
            {
                id: 'conv-1',
                title: 'نمونه گفتگو',
                messages: [],
                timestamp: Date.now(),
                isPinned: false,
            },
        ],
        [],
    );

    const [conversations, setConversations] = useState<Conversation[]>(initialConversations);
    const [activeConversationId, setActiveConversationId] = useState<string | null>(initialConversations[0]?.id ?? null);
    const [filterQuery, setFilterQuery] = useState('');
    const [providerMode, setProviderMode] = useState<ChatProviderMode>('backend');

    const activeConversation = useMemo(
        () => conversations.find((conversation) => conversation.id === activeConversationId),
        [conversations, activeConversationId],
    );

    const filteredConversations = useMemo(() => conversations, [conversations]);

    const value = useMemo(
        () => ({
            conversations,
            setConversations,
            activeConversationId,
            setActiveConversationId,
            activeConversation,
            filterQuery,
            setFilterQuery,
            filteredConversations,
            providerMode,
            setProviderMode,
            chatProvider,
            providers: [chatProvider],
            backendBaseUrl: 'https://test.api',
            isBackendMocked: false,
        }),
        [
            conversations,
            activeConversationId,
            activeConversation,
            filterQuery,
            filteredConversations,
            providerMode,
            chatProvider,
        ],
    );

    return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
};

const setupGuardrailMocks = () => {
    const timestamp = new Date().toISOString();
    guardrailApiMock.fetchStatus.mockResolvedValue({
        conversationId: 'conv-1',
        status: PlanStatus.Idle,
        acknowledged: false,
        cooldownActive: false,
        lastUpdated: timestamp,
    });
    guardrailApiMock.acknowledge.mockResolvedValue({
        conversationId: 'conv-1',
        acknowledged: true,
        acknowledgedAt: timestamp,
    });
    guardrailApiMock.requestOverride.mockResolvedValue({
        conversationId: 'conv-1',
        overrideId: 'override-1',
        status: 'pending',
        submittedAt: timestamp,
    });
};

describe('ChatInterface compliance flow', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setupGuardrailMocks();
    });

    it('blocks execution until the signal disclaimer is acknowledged', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValueOnce({
                text: 'پاسخ تست',
                provider: 'backend',
                warnings: ['محدودیت جدید فعال شده است.'],
                compliance: {
                    disclaimer: 'برای ادامه باید تایید کنید.',
                    acknowledgementRequired: true,
                    acknowledged: false,
                },
            })
            .mockResolvedValue({
                text: 'پاسخ دوم',
                provider: 'backend',
                compliance: {
                    acknowledgementRequired: false,
                    acknowledged: true,
                },
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for tests',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        const textarea = await screen.findByPlaceholderText('هرچیزی بپرسید...');

        await user.type(textarea, 'پیام نخست');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('محدودیت جدید فعال شده است.');

        const acknowledgeButton = await screen.findByRole('button', { name: 'تایید مفاد سیگنال' });
        expect(acknowledgeButton).toBeInTheDocument();

        await user.click(screen.getByText('Dry-Run'));

        await user.clear(textarea);
        await user.type(textarea, 'پیام دوم');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await user.click(acknowledgeButton);

        await user.clear(textarea);
        await user.type(textarea, 'پیام سوم');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(2));
    });
});
