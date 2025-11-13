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
    expect(await screen.findByTestId('conversation-disclaimer-cta')).toBeInTheDocument();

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
    expect(screen.queryByTestId('conversation-disclaimer-cta')).not.toBeInTheDocument();
    });

    it('enters cooldown flow and surfaces guardrail guidance when backend responds with cooldown status', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'کول‌داون فعال شد',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'آغاز پلن');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    await screen.findByText('کول‌داون فعال شده است.');
    const cooldownNotices = await screen.findAllByText('کول‌داون فعال است؛ برای ادامه باید تایید یا Override انجام شود.');
    expect(cooldownNotices.length).toBeGreaterThan(0);
    });

    it('resets override state when guardrail override request fails', async () => {
        guardrailApiMock.requestOverride.mockRejectedValueOnce(new Error('network failure'));
        const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);

        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'کول‌داون فعال شد',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'فعال‌سازی Override');
        await user.keyboard('{Enter}');
        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeCheckbox = await screen.findByRole('checkbox', { name: 'تأییدیه ریسک' });
        await user.click(acknowledgeCheckbox);

        const overrideButton = await screen.findByRole('button', { name: 'Override Cooldown' });
        await user.click(overrideButton);

        await waitFor(async () => {
            const refreshedButton = await screen.findByRole('button', { name: 'Override Cooldown' });
            expect(refreshedButton).not.toBeDisabled();
        });
        expect(await screen.findByRole('button', { name: 'Override Cooldown' })).toHaveTextContent('Override Cooldown');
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
                text: 'کول‌داون فعال شد',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'درخواست Override موفق');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeCheckbox = await screen.findByRole('checkbox', { name: 'تأییدیه ریسک' });
        await user.click(acknowledgeCheckbox);

        const overrideButton = await screen.findByRole('button', { name: 'Override Cooldown' });
        await user.click(overrideButton);

        await waitFor(() => expect(overrideButton).toBeDisabled());
        expect(overrideButton).toHaveTextContent('Override ثبت شد');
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'این پیام خطا ایجاد می‌کند');
        await user.keyboard('{Enter}');

        await screen.findByText('متاسفانه در حال حاضر قادر به پاسخ‌گویی نیستم. لطفا بعدا تلاش کنید.');
        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    await screen.findByText('خطای شبکه');
    await screen.findByText('اتصال به سرویس پاسخ‌دهنده با مشکل مواجه شد. لطفاً اتصال شبکه را بررسی کرده و مجدد تلاش کنید.');

        expect(consoleErrorSpy).toHaveBeenCalled();
        consoleErrorSpy.mockRestore();
    });

    it('surfaces policy guidance when provider returns guardrail policy errors', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'پاسخ با خطای سیاست',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'پیام با خطای سیاست');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('هشدار سیاست');
        expect(
            await screen.findByText(
                /در این درخواست محدودیت‌های سیاستی یا گاردریل فعال شده است\. پیام‌های زیر را بررسی کرده و اقدامات لازم را انجام دهید\./,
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
                text: 'کول‌داون فعال شده است.',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'پیام آزمایشی');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeCheckbox = await screen.findByRole('checkbox', { name: 'تأییدیه ریسک' });
        expect(acknowledgeCheckbox).toBeChecked();
        const cooldownMessages = await screen.findAllByText('کول‌داون فعال شده است.');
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
                text: 'پاسخ با داده‌ها',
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

        const textarea = await screen.findByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'نمایش تاریخچه');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('تایید Guardrail ثبت شد.');
        expect(screen.getByText('شناسه: evt-guardrail-1')).toBeInTheDocument();
        expect(screen.getByText('acknowledged: true')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'تازه‌سازی' })).toBeEnabled();
    });

    it('renders conversation header telemetry badges when the latest bot reply includes metadata', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'پاسخ همراه با متادیتا',
                provider: 'backend',
                latencyMs: 227.6,
                warnings: ['سیگنال نیازمند بررسی دستی است.'],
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'درخواست تحلیل');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

    expect(await screen.findByTestId('conversation-latency-badge')).toHaveTextContent('زمان پاسخ: 228 ms');
        expect(await screen.findByTestId('conversation-warning-badge')).toHaveTextContent('1 هشدار');
        expect(await screen.findByTestId('conversation-error-badge')).toHaveTextContent('1 خطا');
        expect(await screen.findByTestId('conversation-cache-badge')).toHaveTextContent('پاسخ کش‌شده');
    });

    it('persists AI enablement, persona, tone, and execution mode preferences across reloads', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'پاسخ اولیه',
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

        const aiToggle = await screen.findByLabelText('گفت‌وگوی هوش مصنوعی');
        await user.click(aiToggle);

        const executionToggle = await screen.findByLabelText('Dry-Run');
        await user.click(executionToggle);

        const personaSelect = screen.getByLabelText('انتخاب پرسونا') as HTMLSelectElement;
        await user.selectOptions(personaSelect, 'advisor_aggressive');

        const toneSelect = screen.getByLabelText('انتخاب لحن پاسخ') as HTMLSelectElement;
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

        const aiToggleAfterReload = await screen.findByLabelText('گفت‌وگوی هوش مصنوعی');
        expect(aiToggleAfterReload).not.toBeChecked();

        const executionToggleAfterReload = await screen.findByRole('switch', { name: 'اجرای پلن' });
        expect(executionToggleAfterReload).toBeChecked();

        const personaSelectAfterReload = screen.getByLabelText('انتخاب پرسونا') as HTMLSelectElement;
        expect(personaSelectAfterReload.value).toBe('advisor_aggressive');

        const toneSelectAfterReload = screen.getByLabelText('انتخاب لحن پاسخ') as HTMLSelectElement;
        expect(toneSelectAfterReload.value).toBe('optimistic');

        rerendered.unmount();
    });

    it('shows policy error banner when backend flags guardrail violations', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'پاسخ با محدودیت سیاستی',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'چه محدودیتی وجود دارد؟');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('هشدار سیاست');
        await screen.findByText('در این درخواست محدودیت‌های سیاستی یا گاردریل فعال شده است. پیام‌های زیر را بررسی کرده و اقدامات لازم را انجام دهید.');
        const policyOccurrences = await screen.findAllByText('Policy guardrail violation: disclosures required.');
        expect(policyOccurrences.some((element: HTMLElement) => element.closest('[role="alert"]'))).toBe(true);
    });

    it('shows network error banner when backend signals connectivity issues', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'پاسخ با خطای شبکه',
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

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'وضعیت شبکه چگونه است؟');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        await screen.findByText('خطای شبکه');
        await screen.findByText('اتصال به سرویس پاسخ‌دهنده با مشکل مواجه شد. لطفاً اتصال شبکه را بررسی کرده و مجدد تلاش کنید.');
        const networkOccurrences = await screen.findAllByText('Network timeout: upstream service unreachable.');
        expect(networkOccurrences.some((element: HTMLElement) => element.closest('[role="alert"]'))).toBe(true);
    });

    it('passes persona and tone selections to the provider options payload', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: Record<string, unknown>) => Promise<ChatCompletion>>()
            .mockResolvedValue({
                text: 'خروجی با پرسونا متفاوت',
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

        const personaSelect = await screen.findByLabelText('انتخاب پرسونا');
        const toneSelect = await screen.findByLabelText('انتخاب لحن پاسخ');

        await user.selectOptions(personaSelect, 'advisor_aggressive');
        await user.selectOptions(toneSelect, 'optimistic');

        const textarea = screen.getByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'کدام پرسونا فعال است؟');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const providerOptions = generateReply.mock.calls[0]?.[1];
        expect(providerOptions).toMatchObject({ persona: 'advisor_aggressive', tone: 'optimistic' });
    });

    it('persists disclaimer acknowledgement state to localStorage for the active conversation', async () => {
        const generateReply = vi
            .fn<(history: Message[], options?: unknown) => Promise<ChatCompletion>>()
            .mockResolvedValueOnce({
                text: 'پاسخ تست',
                provider: 'backend',
                compliance: {
                    disclaimer: 'برای ادامه تایید لازم است.',
                    acknowledgementRequired: true,
                    acknowledged: false,
                },
            })
            .mockResolvedValue({
                text: 'پاسخ تایید شده',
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

        const textarea = await screen.findByPlaceholderText('هرچیزی بپرسید...');
        await user.type(textarea, 'آیا تایید لازم است؟');
        await user.keyboard('{Enter}');

        await waitFor(() => expect(generateReply).toHaveBeenCalledTimes(1));

        const acknowledgeButton = await screen.findByRole('button', { name: 'تایید مفاد سیگنال' });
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
