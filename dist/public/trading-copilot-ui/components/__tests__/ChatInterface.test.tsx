import { describe, it, expect, vi, beforeEach, beforeAll } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import React, { useMemo, useState } from 'react';
import { ChatInterface, GUARDRAIL_STORAGE_KEY, CHAT_PREFERENCES_STORAGE_KEY } from '../ChatInterface';
import { ChatContext } from '../../contexts/ChatContext';
import type { ChatCompletionProvider, ChatCompletion } from '../../services/chatProvider';
import { PlanStatus, type Conversation, type Message, type ChatProviderMode } from '../../types';
import type { StoredGuardrailState } from '../../contexts/guardrailStorage';

const guardrailApiMock = vi.hoisted(() => ({
    fetchStatus: vi.fn(),
    acknowledge: vi.fn(),
    requestOverride: vi.fn(),
    fetchHistory: vi.fn(),
}));

const auditApiMock = vi.hoisted(() => ({
    recordGuardrailEvent: vi.fn().mockResolvedValue({ eventId: 'stub-event', accepted: true }),
}));

vi.mock('../../services/guardrailService', () => ({
    guardrailApi: guardrailApiMock,
}));

vi.mock('../../services/auditService', () => ({
    auditApi: auditApiMock,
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
                title: 'Sample conversation',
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

    const [guardrailState, setGuardrailState] = useState<Record<string, StoredGuardrailState>>({});

    const persistGuardrailState = (nextState: Record<string, StoredGuardrailState>) => {
        try {
            window.localStorage.setItem(GUARDRAIL_STORAGE_KEY, JSON.stringify(nextState));
        } catch (error) {
            console.warn('Failed to persist guardrail state during test setup', error);
        }
    };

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
            guardrailState,
            updateGuardrailState: (conversationId: string, updates: Partial<StoredGuardrailState>) => {
                setGuardrailState((previous) => {
                    if (!conversationId) {
                        return previous;
                    }
                    const baseline: StoredGuardrailState = previous[conversationId] ?? {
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
                    };
                    const nextEntry: StoredGuardrailState = {
                        guardrailAcknowledged: updates.guardrailAcknowledged ?? baseline.guardrailAcknowledged,
                        signalDisclaimer: {
                            text: updates.signalDisclaimer?.text ?? baseline.signalDisclaimer.text,
                            required: updates.signalDisclaimer?.required ?? baseline.signalDisclaimer.required,
                            acknowledged: updates.signalDisclaimer?.acknowledged ?? baseline.signalDisclaimer.acknowledged,
                        },
                        planStatus: updates.planStatus ?? baseline.planStatus,
                        cooldownActive: updates.cooldownActive ?? baseline.cooldownActive,
                        updatedAt: Date.now(),
                        history: updates.history ?? baseline.history,
                        historyFetchedAt: updates.historyFetchedAt ?? baseline.historyFetchedAt,
                    };
                    const nextState = {
                        ...previous,
                        [conversationId]: nextEntry,
                    };
                    persistGuardrailState(nextState);
                    return nextState;
                });
            },
            clearGuardrailState: (conversationId: string) => {
                setGuardrailState((previous) => {
                    if (!conversationId || !previous[conversationId]) {
                        return previous;
                    }
                    const next = { ...previous };
                    delete next[conversationId];
                    persistGuardrailState(next);
                    return next;
                });
            },
        }),
        [
            conversations,
            activeConversationId,
            activeConversation,
            filterQuery,
            filteredConversations,
            providerMode,
            chatProvider,
            guardrailState,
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
        eventId: 'evt-override-1',
    });
    guardrailApiMock.fetchHistory.mockResolvedValue({
        conversationId: 'conv-1',
        events: [],
    });
};

describe('ChatInterface compliance flow', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setupGuardrailMocks();
        window.localStorage.clear();
        auditApiMock.recordGuardrailEvent.mockClear();
    });

    it('blocks execution until the signal disclaimer is acknowledged', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValueOnce({
                text: 'Test response',
                provider: 'backend',
                warnings: ['A new guardrail limit has been triggered.'],
                compliance: {
                    disclaimer: 'You must acknowledge before continuing.',
                    acknowledgementRequired: true,
                    acknowledged: false,
                },
            })
            .mockResolvedValue({
                text: 'Second response',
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

    const textarea = await screen.findByPlaceholderText('Ask anything...');

    await user.type(textarea, 'First message');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    await screen.findByText('A new guardrail limit has been triggered.');
    expect(await screen.findByTestId('conversation-disclaimer-cta')).toBeInTheDocument();

    const acknowledgeButton = await screen.findByRole('button', { name: 'Acknowledge signal disclaimer' });
        expect(acknowledgeButton).toBeInTheDocument();

        await user.click(screen.getByText('Dry-Run'));

    await user.clear(textarea);
    await user.type(textarea, 'Second message');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await user.click(acknowledgeButton);

    await user.clear(textarea);
    await user.type(textarea, 'Third message');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(2));
    expect(screen.queryByTestId('conversation-disclaimer-cta')).not.toBeInTheDocument();
    });

    it('enters cooldown flow and surfaces guardrail guidance when backend responds with cooldown status', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Cooldown activated',
                provider: 'backend',
                data: {
                    planStatus: PlanStatus.Cooldown,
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

        const dryRunSwitch = await screen.findByLabelText('Dry-Run');
        await user.click(dryRunSwitch);

    const textarea = screen.getByPlaceholderText('Ask anything...');
    await user.type(textarea, 'Plan start');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    const cooldownNotices = await screen.findAllByText('Cooldown is active; acknowledge the risk or request an override to continue.');
    expect(cooldownNotices.length).toBeGreaterThan(0);
    });

    it('resets override state when guardrail override request fails', async () => {
        guardrailApiMock.requestOverride.mockRejectedValueOnce(new Error('network failure'));
        const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);

        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Cooldown activated',
                provider: 'backend',
                data: {
                    planStatus: PlanStatus.Cooldown,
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

        const dryRunSwitch = await screen.findByLabelText('Dry-Run');
        await user.click(dryRunSwitch);

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Override activation');
        await user.keyboard('{Enter}');
        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeCheckbox = await screen.findByRole('checkbox', { name: 'Risk acknowledgement' });
        await user.click(acknowledgeCheckbox);

    const overrideButton = await screen.findByRole('button', { name: 'Submit cooldown override' });
        await user.click(overrideButton);

        await waitFor(async () => {
            const refreshedButton = await screen.findByRole('button', { name: 'Submit cooldown override' });
            expect(refreshedButton).not.toBeDisabled();
        });
    expect(await screen.findByRole('button', { name: 'Submit cooldown override' })).toHaveTextContent('Submit cooldown override');
        expect(guardrailApiMock.requestOverride).toHaveBeenCalledTimes(1);
        expect(consoleErrorSpy).toHaveBeenCalled();
        expect(auditApiMock.recordGuardrailEvent).toHaveBeenCalledWith(
            expect.objectContaining({
                conversationId: 'conv-1',
                eventType: 'override_failed',
            }),
        );

        consoleErrorSpy.mockRestore();
    });

    it('locks override controls once override request succeeds', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Cooldown activated',
                provider: 'backend',
                data: {
                    planStatus: PlanStatus.Cooldown,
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

        const dryRunSwitch = await screen.findByLabelText('Dry-Run');
        await user.click(dryRunSwitch);

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Successful override request');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeCheckbox = await screen.findByRole('checkbox', { name: 'Risk acknowledgement' });
        await user.click(acknowledgeCheckbox);

    const overrideButton = await screen.findByRole('button', { name: 'Submit cooldown override' });
        await user.click(overrideButton);

        await waitFor(() => expect(overrideButton).toBeDisabled());
        expect(overrideButton).toHaveTextContent('Override submitted');
        expect(auditApiMock.recordGuardrailEvent).toHaveBeenCalledWith(
            expect.objectContaining({
                conversationId: 'conv-1',
                eventType: 'override_requested',
            }),
        );
    });

    it('falls back to error response when provider throws', async () => {
        const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);

        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockRejectedValue(new Error('provider failure'));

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

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'This message triggers an error');
        await user.keyboard('{Enter}');

        await screen.findByText('I am unable to respond right now. Please try again later.');
        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    await screen.findByText('Network error');
    await screen.findByText('The chat service is unreachable right now. Check connectivity and try again.');

        expect(consoleErrorSpy).toHaveBeenCalled();
        consoleErrorSpy.mockRestore();
    });

    it('surfaces policy guidance when provider returns guardrail policy errors', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Response with policy error',
                provider: 'backend',
                data: {
                    planStatus: PlanStatus.Idle,
                },
                errors: ['Policy violation: leverage cap exceeded'],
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

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Message with policy error');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('Policy warning');
        expect(
            await screen.findByText(
                'This request triggered policy or guardrail limits. Review the messages below and take the required action.',
            ),
        ).toBeInTheDocument();
    const policyErrors = await screen.findAllByText(/Policy violation: leverage cap exceeded/);
    expect(policyErrors.length).toBeGreaterThan(0);
    });

    it('hydrates guardrail state from fetch status on mount', async () => {
        const timestamp = new Date().toISOString();
        guardrailApiMock.fetchStatus.mockResolvedValueOnce({
            conversationId: 'conv-1',
            status: PlanStatus.Cooldown,
            acknowledged: true,
            cooldownActive: true,
            lastUpdated: timestamp,
        });

        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Cooldown is active.',
                provider: 'backend',
                data: {
                    planStatus: PlanStatus.Cooldown,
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

        expect(await screen.findByTestId('conversation-cooldown-badge')).toBeInTheDocument();

        const dryRunSwitch = await screen.findByLabelText('Dry-Run');
        await user.click(dryRunSwitch);

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Test message');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeCheckbox = await screen.findByRole('checkbox', { name: 'Risk acknowledgement' });
        expect(acknowledgeCheckbox).toBeChecked();
        const cooldownMessages = await screen.findAllByText('Cooldown is active.');
        expect(cooldownMessages.length).toBeGreaterThan(0);
    });

    it('renders guardrail audit history entries fetched for the active conversation', async () => {
        const historyTimestamp = new Date().toISOString();
        guardrailApiMock.fetchHistory.mockResolvedValue({
            conversationId: 'conv-1',
            events: [
                {
                    eventId: 'evt-guardrail-1',
                    conversationId: 'conv-1',
                    eventType: 'guardrail_acknowledged',
                    eventTimestamp: historyTimestamp,
                    payload: { acknowledged: true },
                    receivedAt: historyTimestamp,
                },
            ],
        });

        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Response with data',
                provider: 'backend',
                data: {
                    planStatus: PlanStatus.Idle,
                },
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for history test',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        await waitFor(() => expect(guardrailApiMock.fetchHistory).toHaveBeenCalledWith('conv-1', 50));

        const textarea = await screen.findByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Show history');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('Guardrail acknowledgement recorded.');
        expect(screen.getByText('ID: evt-guardrail-1')).toBeInTheDocument();
        expect(screen.getByText('acknowledged: true')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Refresh' })).toBeEnabled();
    });

    it('renders conversation header telemetry badges when the latest bot reply includes metadata', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Response with metadata',
                provider: 'backend',
                latencyMs: 227.6,
                warnings: ['The signal requires manual review.'],
                errors: ['Execution fallback engaged.'],
                cached: true,
                data: {
                    planStatus: PlanStatus.Warning,
                },
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for telemetry badge test',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        const dryRunSwitch = await screen.findByLabelText('Dry-Run');
        await user.click(dryRunSwitch);

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Analysis request');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    expect(await screen.findByTestId('conversation-latency-badge')).toHaveTextContent('Response time: 228 ms');
        expect(await screen.findByTestId('conversation-warning-badge')).toHaveTextContent('1 warnings');
        expect(await screen.findByTestId('conversation-error-badge')).toHaveTextContent('1 errors');
        expect(await screen.findByTestId('conversation-cache-badge')).toHaveTextContent('Cached response');
    });

    it('persists AI enablement, persona, tone, and execution mode preferences across reloads', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Initial response',
                provider: 'backend',
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for preference persistence test',
            generateReply,
        };

        const user = userEvent.setup();
        const renderInterface = () =>
            render(
                <ChatTestProvider chatProvider={mockChatProvider}>
                    <ChatInterface />
                </ChatTestProvider>,
            );

        const { unmount } = renderInterface();

        const aiToggle = await screen.findByLabelText('AI conversation');
        await user.click(aiToggle);

        const executionToggle = await screen.findByLabelText('Dry-Run');
        await user.click(executionToggle);

        const personaSelect = screen.getByLabelText('Select persona') as HTMLSelectElement;
        await user.selectOptions(personaSelect, 'advisor_aggressive');

        const toneSelect = screen.getByLabelText('Select response tone') as HTMLSelectElement;
        await user.selectOptions(toneSelect, 'optimistic');

        const storedPreferences = JSON.parse(window.localStorage.getItem(CHAT_PREFERENCES_STORAGE_KEY) ?? '{}');
        expect(storedPreferences).toMatchObject({
            isAiConversationEnabled: false,
            isDryRun: false,
            selectedPersona: 'advisor_aggressive',
            selectedTone: 'optimistic',
        });

        unmount();
        const rerendered = renderInterface();

        const aiToggleAfterReload = await screen.findByLabelText('AI conversation');
        expect(aiToggleAfterReload).not.toBeChecked();

        const executionToggleAfterReload = await screen.findByRole('switch', { name: 'Execute plan' });
        expect(executionToggleAfterReload).toBeChecked();

        const personaSelectAfterReload = screen.getByLabelText('Select persona') as HTMLSelectElement;
        expect(personaSelectAfterReload.value).toBe('advisor_aggressive');

        const toneSelectAfterReload = screen.getByLabelText('Select response tone') as HTMLSelectElement;
        expect(toneSelectAfterReload.value).toBe('optimistic');

        rerendered.unmount();
    });

    it('shows policy error banner when backend flags guardrail violations', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Response with policy limits',
                provider: 'backend',
                errors: ['Policy guardrail violation: disclosures required.'],
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for policy error test',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'What limitation is active?');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('Policy warning');
        await screen.findByText('This request triggered policy or guardrail limits. Review the messages below and take the required action.');
        const policyOccurrences = await screen.findAllByText('Policy guardrail violation: disclosures required.');
        expect(policyOccurrences.some((element: HTMLElement) => element.closest('[role="alert"]'))).toBe(true);
    });

    it('shows network error banner when backend signals connectivity issues', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Response with network error',
                provider: 'backend',
                errors: ['Network timeout: upstream service unreachable.'],
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for network error test',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'What is the network status?');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('Network error');
        await screen.findByText('The chat service is unreachable right now. Check connectivity and try again.');
        const networkOccurrences = await screen.findAllByText('Network timeout: upstream service unreachable.');
        expect(networkOccurrences.some((element: HTMLElement) => element.closest('[role="alert"]'))).toBe(true);
    });

    it('passes persona and tone selections to the provider options payload', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: Record<string, unknown>) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'Output with alternate persona',
                provider: 'backend',
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for persona test',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        const personaSelect = await screen.findByLabelText('Select persona');
        const toneSelect = await screen.findByLabelText('Select response tone');

        await user.selectOptions(personaSelect, 'advisor_aggressive');
        await user.selectOptions(toneSelect, 'optimistic');

        const textarea = screen.getByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Which persona is active?');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const providerOptions = generateReply.mock.calls[0]?.[1];
        expect(providerOptions).toMatchObject({ persona: 'advisor_aggressive', tone: 'optimistic' });
    });

    it('persists disclaimer acknowledgement state to localStorage for the active conversation', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValueOnce({
                text: 'Test response',
                provider: 'backend',
                compliance: {
                    disclaimer: 'Acknowledgement is required to continue.',
                    acknowledgementRequired: true,
                    acknowledged: false,
                },
            })
            .mockResolvedValue({
                text: 'Acknowledged response',
                provider: 'backend',
                compliance: {
                    acknowledgementRequired: false,
                    acknowledged: true,
                },
            });

        const mockChatProvider: ChatCompletionProvider = {
            id: 'backend',
            name: 'Backend',
            description: 'Mock backend for storage test',
            generateReply,
        };

        const user = userEvent.setup();
        render(
            <ChatTestProvider chatProvider={mockChatProvider}>
                <ChatInterface />
            </ChatTestProvider>,
        );

        const textarea = await screen.findByPlaceholderText('Ask anything...');
        await user.type(textarea, 'Is acknowledgement required?');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeButton = await screen.findByRole('button', { name: 'Acknowledge signal disclaimer' });
        await user.click(acknowledgeButton);

        let storageRaw: string | null = null;
        await waitFor(() => {
            storageRaw = window.localStorage.getItem(GUARDRAIL_STORAGE_KEY);
            expect(storageRaw).toBeTruthy();
        });
        const parsed = storageRaw ? JSON.parse(storageRaw) : {};
    const conversationEntry = parsed['conv-1'];
        expect(conversationEntry?.signalDisclaimer?.acknowledged).toBe(true);
        expect(auditApiMock.recordGuardrailEvent).toHaveBeenCalledWith(
            expect.objectContaining({
                conversationId: 'conv-1',
                eventType: 'signal_disclaimer_acknowledged',
            }),
        );
    });
});
