import React, { Suspense, lazy, useState, useRef, useEffect, useCallback, useMemo } from 'react';
import {
    Message,
    Sender,
    PlanStatus,
    BotResponseData,
    Conversation,
    type GuardrailAuditEventType,
    type GuardrailAuditEvent,
} from '../types';
import { PlusIcon, SendIcon, MicIcon, PaperclipIcon, CompassIcon, UserIcon, AlertTriangleIcon } from './icons';
import { Switch } from './common/Switch';
import { ErrorBoundary } from './common/ErrorBoundary';
import { useChatContext } from '../contexts/ChatContext';
import type { StoredGuardrailState } from '../contexts/guardrailStorage';
import { cloneBotResponse } from '../mocks/chatMocks';
import { guardrailApi } from '../services/guardrailService';
import { auditApi } from '../services/auditService';
import type { ChatCompletion } from '../services/chatProvider';
import { PlanStatusDisplay } from './common/PlanStatusDisplay';

const MessageCards = lazy(() => import('./MessageCards'));

const PERSONA_OPTIONS = [
    { value: 'advisor_balanced', label: 'Balanced Advisor' },
    { value: 'advisor_aggressive', label: 'Aggressive Advisor' },
    { value: 'advisor_defensive', label: 'Defensive Advisor' },
];

const TONE_OPTIONS = [
    { value: 'balanced', label: 'Balanced' },
    { value: 'optimistic', label: 'Optimistic' },
    { value: 'cautious', label: 'Cautious' },
];

export { GUARDRAIL_STORAGE_KEY } from '../contexts/guardrailStorage';

const messageCardsFallback = (
    <div className="rounded-lg border border-gray-200 dark:border-gray-700 bg-white/70 dark:bg-gray-800/60 p-4 text-center text-xs text-gray-600 dark:text-gray-300">
    <p>Loading analysis cards...</p>
    <p className="mt-1 text-[0.7rem] text-gray-400 dark:text-gray-500">Loading insight cards...</p>
    </div>
);

const messageCardsErrorFallback = (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/40 dark:text-red-200">
    <p>Unable to display the insight cards.</p>
        <p className="mt-1 text-[0.7rem] text-red-500 dark:text-red-300">Unable to render insight cards.</p>
    </div>
);

const GUARDRAIL_HISTORY_TTL_MS = 2 * 60 * 1000;
const GUARDRAIL_HISTORY_MAX_EVENTS = 50;

type ErrorBannerType = 'network' | 'policy' | 'general';

interface ErrorBannerState {
    type: ErrorBannerType;
    message: string;
    details?: string[];
}

type SignalDisclaimerState = {
    text?: string;
    required: boolean;
    acknowledged: boolean;
};

const ERROR_BANNER_CONTENT: Record<ErrorBannerType, { title: string; description: string; container: string; icon: string }> = {
    network: {
    title: 'Network error',
    description: 'The chat service is unreachable right now. Check connectivity and try again.',
        container: 'rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800 dark:border-blue-700 dark:bg-blue-950/60 dark:text-blue-100',
        icon: 'text-blue-500 dark:text-blue-300',
    },
    policy: {
    title: 'Policy warning',
    description: 'This request triggered policy or guardrail limits. Review the messages below and take the required action.',
        container: 'rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-600 dark:bg-amber-950/40 dark:text-amber-100',
        icon: 'text-amber-600 dark:text-amber-300',
    },
    general: {
    title: 'Service error',
    description: 'Something went wrong while generating a response. Try again or contact the support team.',
        container: 'rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-700 dark:bg-red-950/60 dark:text-red-100',
        icon: 'text-red-500 dark:text-red-300',
    },
};

const classifyCompletionErrorType = (errorMessage: string): ErrorBannerType => {
    const normalized = errorMessage.toLowerCase();
    if (
        normalized.includes('policy') ||
        normalized.includes('guardrail') ||
        normalized.includes('compliance') ||
        normalized.includes('disclaimer') ||
        normalized.includes('quota')
    ) {
        return 'policy';
    }
    if (
        normalized.includes('network') ||
        normalized.includes('timeout') ||
        normalized.includes('gateway') ||
        normalized.includes('unreachable') ||
        normalized.includes('connect')
    ) {
        return 'network';
    }
    return 'general';
};

const formatConversationTimestamp = (timestamp?: number | null): string | null => {
    if (!timestamp) {
        return null;
    }
    try {
    return new Date(timestamp).toLocaleString('en-US', {
            dateStyle: 'short',
            timeStyle: 'short',
        });
    } catch (error) {
        console.warn('Failed to format conversation timestamp', error);
        return null;
    }
};

const countValidMessages = (entries?: string[] | null): number => {
    if (!Array.isArray(entries)) {
        return 0;
    }
    return entries.reduce((total, entry) => {
        return entry && entry.trim().length > 0 ? total + 1 : total;
    }, 0);
};

type ChatPreferences = {
    isAiConversationEnabled: boolean;
    isDryRun: boolean;
    selectedPersona: string;
    selectedTone: string;
};

const CHAT_PREFERENCES_STORAGE_KEY = 'trading-copilot.chat-preferences';

const DEFAULT_CHAT_PREFERENCES: ChatPreferences = {
    isAiConversationEnabled: true,
    isDryRun: true,
    selectedPersona: PERSONA_OPTIONS[0]?.value ?? 'advisor_balanced',
    selectedTone: TONE_OPTIONS[0]?.value ?? 'balanced',
};

const normalizeChatPreferences = (raw: Partial<ChatPreferences> | null): ChatPreferences => {
    const persona = PERSONA_OPTIONS.some((option) => option.value === raw?.selectedPersona)
        ? raw?.selectedPersona
        : DEFAULT_CHAT_PREFERENCES.selectedPersona;
    const tone = TONE_OPTIONS.some((option) => option.value === raw?.selectedTone)
        ? raw?.selectedTone
        : DEFAULT_CHAT_PREFERENCES.selectedTone;
    return {
        isAiConversationEnabled:
            typeof raw?.isAiConversationEnabled === 'boolean'
                ? raw.isAiConversationEnabled
                : DEFAULT_CHAT_PREFERENCES.isAiConversationEnabled,
        isDryRun: typeof raw?.isDryRun === 'boolean' ? raw.isDryRun : DEFAULT_CHAT_PREFERENCES.isDryRun,
        selectedPersona: persona ?? DEFAULT_CHAT_PREFERENCES.selectedPersona,
        selectedTone: tone ?? DEFAULT_CHAT_PREFERENCES.selectedTone,
    };
};

const readChatPreferences = (): ChatPreferences => {
    if (typeof window === 'undefined') {
        return DEFAULT_CHAT_PREFERENCES;
    }
    try {
        const payload = window.localStorage.getItem(CHAT_PREFERENCES_STORAGE_KEY);
        if (!payload) {
            return DEFAULT_CHAT_PREFERENCES;
        }
        const parsed = JSON.parse(payload) as Partial<ChatPreferences> | null;
        return normalizeChatPreferences(parsed);
    } catch (error) {
        console.warn('Failed to read chat preferences from storage', error);
        return DEFAULT_CHAT_PREFERENCES;
    }
};

const writeChatPreferences = (preferences: ChatPreferences): void => {
    if (typeof window === 'undefined') {
        return;
    }
    try {
        window.localStorage.setItem(CHAT_PREFERENCES_STORAGE_KEY, JSON.stringify(preferences));
    } catch (error) {
        console.warn('Failed to persist chat preferences', error);
    }
};

export { CHAT_PREFERENCES_STORAGE_KEY };

export const ChatInterface: React.FC = () => {

    const {
        activeConversation,
        activeConversationId,
        setConversations,
        chatProvider,
        guardrailState,
        updateGuardrailState,
    } = useChatContext();
    const storedPreferences = useMemo(() => readChatPreferences(), []);
    const [input, setInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);

    // Settings States
    const [isAiConversationEnabled, setAiConversationEnabled] = useState<boolean>(storedPreferences.isAiConversationEnabled);
    const [isDryRun, setDryRun] = useState<boolean>(storedPreferences.isDryRun);
    const [currentPlanStatus, setCurrentPlanStatus] = useState<PlanStatus>(PlanStatus.Idle);
    const [guardrailAcknowledged, setGuardrailAcknowledged] = useState(false);
    const [overrideRequested, setOverrideRequested] = useState(false);
    const [cooldownActive, setCooldownActive] = useState(false);
    const [errorBanner, setErrorBanner] = useState<ErrorBannerState | null>(null);
    const [cooldownNotice, setCooldownNotice] = useState<string | null>(null);
    const [isHistoryLoading, setHistoryLoading] = useState(false);
    const [historyError, setHistoryError] = useState<string | null>(null);
    const [isDisclaimerModalOpen, setDisclaimerModalOpen] = useState(false);
    const [selectedPersona, setSelectedPersona] = useState<string>(storedPreferences.selectedPersona);
    const [selectedTone, setSelectedTone] = useState<string>(storedPreferences.selectedTone);
    const [signalDisclaimer, setSignalDisclaimer] = useState<SignalDisclaimerState>({
        text: undefined,
        required: false,
        acknowledged: false,
    });
    const previousPlanStatusRef = useRef<PlanStatus>(PlanStatus.Idle);
    const lastLocalGuardrailAckUpdateRef = useRef<number>(0);
    const previousConversationIdRef = useRef<string | null>(null);
    const updateGuardrailStateRef = useRef(updateGuardrailState);
    const guardrailStateRef = useRef(guardrailState);
    const historyRequestRef = useRef<{ id: number; conversationId: string | null }>({ id: 0, conversationId: null });

    useEffect(() => {
        updateGuardrailStateRef.current = updateGuardrailState;
    }, [updateGuardrailState]);

    useEffect(() => {
        guardrailStateRef.current = guardrailState;
    }, [guardrailState]);

    const fetchGuardrailHistory = useCallback(
        async (conversationId: string, options: { force?: boolean } = {}) => {
            const { force = false } = options;
            const state = guardrailStateRef.current[conversationId];
            const lastFetchedAt = state?.historyFetchedAt ?? 0;
            const hasHistory = Array.isArray(state?.history);
            const now = Date.now();
            if (!force && hasHistory && lastFetchedAt && now - lastFetchedAt < GUARDRAIL_HISTORY_TTL_MS) {
                setHistoryError(null);
                return;
            }

            const requestId = Date.now();
            historyRequestRef.current = { id: requestId, conversationId };

            setHistoryLoading(true);
            setHistoryError(null);

            try {
                const response = await guardrailApi.fetchHistory(conversationId, GUARDRAIL_HISTORY_MAX_EVENTS);
                if (
                    historyRequestRef.current.id !== requestId ||
                    historyRequestRef.current.conversationId !== conversationId
                ) {
                    return;
                }
                updateGuardrailStateRef.current?.(conversationId, {
                    history: response.events ?? [],
                    historyFetchedAt: Date.now(),
                });
                setHistoryError(null);
            } catch (error) {
                if (
                    historyRequestRef.current.id !== requestId ||
                    historyRequestRef.current.conversationId !== conversationId
                ) {
                    return;
                }
                console.warn('Failed to fetch guardrail history', error);
                setHistoryError(error instanceof Error ? error.message : 'Failed to load history');
            } finally {
                if (
                    historyRequestRef.current.id === requestId &&
                    historyRequestRef.current.conversationId === conversationId
                ) {
                    setHistoryLoading(false);
                }
            }
        },
        [],
    );

    useEffect(() => {
        if (!activeConversationId) {
            historyRequestRef.current = { id: 0, conversationId: null };
            setHistoryLoading(false);
            setHistoryError(null);
            return;
        }
        if (typeof window === 'undefined') {
            return;
        }

        fetchGuardrailHistory(activeConversationId).catch((error) => {
            console.warn('Failed to load guardrail history on conversation change', error);
        });

        const intervalId = window.setInterval(() => {
            fetchGuardrailHistory(activeConversationId).catch((error) => {
                console.warn('Failed to refresh guardrail history on interval', error);
            });
        }, GUARDRAIL_HISTORY_TTL_MS);

        return () => {
            window.clearInterval(intervalId);
        };
    }, [activeConversationId, fetchGuardrailHistory]);

    useEffect(() => {
        writeChatPreferences({
            isAiConversationEnabled,
            isDryRun,
            selectedPersona,
            selectedTone,
        });
    }, [isAiConversationEnabled, isDryRun, selectedPersona, selectedTone]);

    const chatEndRef = useRef<HTMLDivElement>(null);
    const latestBotMessage = useMemo(() => {
        if (!activeConversation) {
            return null;
        }
        for (let index = activeConversation.messages.length - 1; index >= 0; index -= 1) {
            const candidate = activeConversation.messages[index];
            if (candidate.sender === Sender.Bot && !candidate.isProcessing) {
                return candidate;
            }
        }
        return null;
    }, [activeConversation]);

    const headerLatencyMs = useMemo(() => {
        const latency = latestBotMessage?.latencyMs;
        if (typeof latency !== 'number' || Number.isNaN(latency)) {
            return null;
        }
        const rounded = Math.round(latency);
        return rounded >= 0 ? rounded : null;
    }, [latestBotMessage]);

    const headerWarningCount = useMemo(() => countValidMessages(latestBotMessage?.warnings), [latestBotMessage]);
    const headerErrorCount = useMemo(() => countValidMessages(latestBotMessage?.errors), [latestBotMessage]);
    const isHeaderCached = Boolean(latestBotMessage?.cached);
    const conversationUpdatedLabel = useMemo(() => {
        if (!activeConversation) {
            return null;
        }
        return formatConversationTimestamp(activeConversation.timestamp);
    }, [activeConversation]);

    const conversationTitle = useMemo(() => {
        if (!activeConversation) {
            return '';
        }
    return activeConversation.title?.trim() || 'Current conversation';
    }, [activeConversation]);
    const activeGuardrailState: StoredGuardrailState | undefined = activeConversationId
        ? (guardrailState[activeConversationId] as StoredGuardrailState | undefined)
        : undefined;
    const guardrailHistory: GuardrailAuditEvent[] = Array.isArray(activeGuardrailState?.history)
        ? activeGuardrailState!.history!
        : [];
    const guardrailHistoryFetchedAt = activeGuardrailState?.historyFetchedAt ?? null;
    const recordGuardrailAudit = useCallback(
        (conversationId: string, eventType: GuardrailAuditEventType, payload?: Record<string, unknown>) => {
            auditApi
                .recordGuardrailEvent({
                    conversationId,
                    eventType,
                    timestamp: Date.now(),
                    payload,
                })
                .then(() => {
                    void fetchGuardrailHistory(conversationId, { force: true }).catch((error) => {
                        console.warn('Failed to refresh guardrail history after audit event', error);
                    });
                })
                .catch((error) => {
                    console.warn('Failed to record guardrail audit event', error);
                });
        },
        [fetchGuardrailHistory],
    );

    const handleRefreshGuardrailHistory = useCallback(() => {
        if (!activeConversationId) {
            return;
        }
        fetchGuardrailHistory(activeConversationId, { force: true }).catch((error) => {
            console.warn('Failed to refresh guardrail history on demand', error);
        });
    }, [activeConversationId, fetchGuardrailHistory]);
    
    const scrollToBottom = () => { chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }); };
    useEffect(() => { scrollToBottom(); }, [activeConversation?.messages]);
    useEffect(() => {
        previousPlanStatusRef.current = currentPlanStatus;
    }, [currentPlanStatus]);

    useEffect(() => {
        console.log('ack_change', guardrailAcknowledged);
    }, [guardrailAcknowledged]);

    useEffect(() => {
        const conversationChanged = previousConversationIdRef.current !== activeConversationId;

        if (conversationChanged) {
            setSignalDisclaimer({ text: undefined, required: false, acknowledged: false });
            setErrorBanner(null);
            setCooldownNotice(null);
            setDisclaimerModalOpen(false);
            lastLocalGuardrailAckUpdateRef.current = activeGuardrailState?.updatedAt ?? 0;
        }

        if (activeConversationId && activeGuardrailState) {
            setSignalDisclaimer({
                text: activeGuardrailState.signalDisclaimer.text,
                required: activeGuardrailState.signalDisclaimer.required,
                acknowledged: activeGuardrailState.signalDisclaimer.acknowledged,
            });

            const isStaleAck = activeGuardrailState.updatedAt < lastLocalGuardrailAckUpdateRef.current;
            if (!isStaleAck && guardrailAcknowledged !== activeGuardrailState.guardrailAcknowledged) {
                console.log('ack_set_effect_stored', {
                    conversationId: activeConversationId,
                    value: activeGuardrailState.guardrailAcknowledged,
                    updatedAt: activeGuardrailState.updatedAt,
                    lastLocal: lastLocalGuardrailAckUpdateRef.current,
                });
                setGuardrailAcknowledged(activeGuardrailState.guardrailAcknowledged);
            }
            if (!isStaleAck) {
                lastLocalGuardrailAckUpdateRef.current = activeGuardrailState.updatedAt;
            }

            setCooldownActive(Boolean(activeGuardrailState.cooldownActive));
            setCurrentPlanStatus(activeGuardrailState.planStatus ?? PlanStatus.Idle);
        } else if (conversationChanged) {
            lastLocalGuardrailAckUpdateRef.current = Date.now();
            console.log('ack_set_effect_conversation_reset', {
                conversationId: activeConversationId,
                value: false,
            });
            setGuardrailAcknowledged(false);
            setCooldownActive(false);
            setCurrentPlanStatus(PlanStatus.Idle);
        } else if (!activeConversationId) {
            lastLocalGuardrailAckUpdateRef.current = Date.now();
            console.log('ack_set_effect_no_conversation', { value: false });
            setGuardrailAcknowledged(false);
            setCooldownActive(false);
        }

        previousConversationIdRef.current = activeConversationId;
    }, [activeConversationId, activeGuardrailState, guardrailAcknowledged]);

    useEffect(() => {
        if (!isDisclaimerModalOpen) {
            return;
        }

        const handleKeyDown = (event: KeyboardEvent) => {
            if (event.key === 'Escape') {
                setDisclaimerModalOpen(false);
            }
        };

        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [isDisclaimerModalOpen]);

    useEffect(() => {
        if (!activeConversationId) {
            lastLocalGuardrailAckUpdateRef.current = Date.now();
            console.log('ack_set_effect_inactive', { value: false });
            setGuardrailAcknowledged(false);
            setOverrideRequested(false);
            setCooldownActive(false);
            setCurrentPlanStatus(PlanStatus.Idle);
            return;
        }

        let isCancelled = false;
        const requestIssuedAt = Date.now();
        const updateGuardrailStateCurrent = updateGuardrailStateRef.current;
        guardrailApi
            .fetchStatus(activeConversationId)
            .then((status) => {
                if (isCancelled) {
                    return;
                }
                if (requestIssuedAt < lastLocalGuardrailAckUpdateRef.current) {
                    console.log('ack_skip_fetch_status_stale', {
                        conversationId: activeConversationId,
                        status,
                        requestIssuedAt,
                        lastLocal: lastLocalGuardrailAckUpdateRef.current,
                    });
                    return;
                }
                lastLocalGuardrailAckUpdateRef.current = Date.now();
                console.log('ack_set_fetch_status', {
                    conversationId: activeConversationId,
                    value: status.acknowledged,
                });
                setGuardrailAcknowledged(status.acknowledged);
                setCooldownActive(status.cooldownActive);
                setOverrideRequested(false);
                setCurrentPlanStatus(status.status ?? PlanStatus.Idle);
                updateGuardrailStateCurrent?.(activeConversationId, {
                    guardrailAcknowledged: status.acknowledged,
                    cooldownActive: status.cooldownActive,
                    planStatus: status.status ?? PlanStatus.Idle,
                });
            })
            .catch((error) => {
                console.warn('Failed to fetch guardrail status; continuing with local state.', error);
                if (!isCancelled) {
                    if (requestIssuedAt < lastLocalGuardrailAckUpdateRef.current) {
                        console.log('ack_skip_fetch_status_error_stale', {
                            conversationId: activeConversationId,
                            requestIssuedAt,
                            lastLocal: lastLocalGuardrailAckUpdateRef.current,
                        });
                        return;
                    }
                    lastLocalGuardrailAckUpdateRef.current = Date.now();
                    console.log('ack_set_fetch_status_error', {
                        conversationId: activeConversationId,
                        value: false,
                    });
                    setGuardrailAcknowledged(false);
                    setCooldownActive(false);
                    setOverrideRequested(false);
                    updateGuardrailStateCurrent?.(activeConversationId, {
                        guardrailAcknowledged: false,
                        cooldownActive: false,
                    });
                }
            });

        return () => {
            isCancelled = true;
        };
    }, [activeConversationId]);

    const handleGuardrailAcknowledge = useCallback(
        (value: boolean) => {
            if (!activeConversationId) {
                lastLocalGuardrailAckUpdateRef.current = Date.now();
                console.log('ack_set_local_no_conversation', { value });
                setGuardrailAcknowledged(value);
                if (!value) {
                    setOverrideRequested(false);
                }
                setDisclaimerModalOpen(false);
                return;
            }

            const previousValue = guardrailAcknowledged;
            const conversationId = activeConversationId;
            const acknowledgementTimestamp = Date.now();
            lastLocalGuardrailAckUpdateRef.current = acknowledgementTimestamp;
            console.log('ack_set_local', { value, conversationId });
            setGuardrailAcknowledged(value);
            setDisclaimerModalOpen(false);
            updateGuardrailState(conversationId, {
                guardrailAcknowledged: value,
                signalDisclaimer: {
                    text: signalDisclaimer.text,
                    required: signalDisclaimer.required,
                    acknowledged: signalDisclaimer.acknowledged,
                },
                updatedAt: acknowledgementTimestamp,
            });

            guardrailApi
                .acknowledge({
                    conversationId,
                    acknowledged: value,
                    timestamp: Date.now(),
                })
                .then(() => {
                    if (!value) {
                        setOverrideRequested(false);
                    }
                    recordGuardrailAudit(conversationId, value ? 'guardrail_acknowledged' : 'guardrail_acknowledgement_revoked', {
                        acknowledged: value,
                    });
                })
                .catch((error) => {
                    console.error('Failed to update guardrail acknowledgement', error);
                    lastLocalGuardrailAckUpdateRef.current = Date.now();
                    console.log('ack_set_local_revert', { conversationId, value: previousValue });
                    setGuardrailAcknowledged(previousValue);
                    updateGuardrailState(conversationId, {
                        guardrailAcknowledged: previousValue,
                    });
                });
        },
    [activeConversationId, guardrailAcknowledged, signalDisclaimer, recordGuardrailAudit, updateGuardrailState],
    );

    const handleGuardrailOverride = useCallback(() => {
        if (!guardrailAcknowledged || isDryRun || !activeConversationId) {
            return;
        }

        const previousStatus = previousPlanStatusRef.current;
        const conversationId = activeConversationId;
        setOverrideRequested(true);
        setCurrentPlanStatus(PlanStatus.InProgress);
        setCooldownActive(false);

        guardrailApi
            .requestOverride({ conversationId })
            .then((response) => {
                recordGuardrailAudit(conversationId, 'override_requested', {
                    overrideId: response.overrideId,
                    status: response.status,
                });
            })
            .catch((error) => {
                console.error('Failed to request guardrail override', error);
                setOverrideRequested(false);
                setCurrentPlanStatus(previousStatus);
                lastLocalGuardrailAckUpdateRef.current = Date.now();
                console.log('ack_set_override_failure', { conversationId, value: true });
                setGuardrailAcknowledged(true);
                updateGuardrailState(conversationId, {
                    guardrailAcknowledged: true,
                });
                console.log('override_failed_reset', {
                    previousStatus,
                    guardrailAcknowledged: true,
                });
                recordGuardrailAudit(conversationId, 'override_failed', {
                    message: error instanceof Error ? error.message : 'unknown failure',
                });
            });
    }, [activeConversationId, guardrailAcknowledged, isDryRun, recordGuardrailAudit, updateGuardrailState]);

    const handleAcceptSignalDisclaimer = useCallback(() => {
        setSignalDisclaimer((previous: SignalDisclaimerState) => ({
            text: previous.text,
            required: previous.required,
            acknowledged: true,
        }));
        if (!activeConversationId || signalDisclaimer.acknowledged) {
            return;
        }
        updateGuardrailState(activeConversationId, {
            signalDisclaimer: {
                text: signalDisclaimer.text,
                required: signalDisclaimer.required,
                acknowledged: true,
            },
        });
        recordGuardrailAudit(activeConversationId, 'signal_disclaimer_acknowledged', {
            disclaimer: signalDisclaimer.text,
            required: signalDisclaimer.required,
        });
    }, [activeConversationId, recordGuardrailAudit, signalDisclaimer, updateGuardrailState]);
    
    const handleSendMessage = useCallback(async () => {
        if (!input.trim() || isLoading || !activeConversation || !activeConversationId) {
            return;
        }

        const executionBlocked = !isDryRun && signalDisclaimer.required && !signalDisclaimer.acknowledged;
        if (executionBlocked) {
            return;
        }

        const timestamp = Date.now();
        const userMessage: Message = {
            id: `${timestamp}`,
            sender: Sender.User,
            text: input,
            timestamp,
        };
        const botMessageId = `${timestamp + 1}`;
        const historySnapshot = [...activeConversation.messages];

        setInput('');
        setIsLoading(true);
    setCurrentPlanStatus(isDryRun ? PlanStatus.Idle : PlanStatus.InProgress);
    setErrorBanner(null);

        setConversations((previous: Conversation[]) =>
            previous.map((conversation: Conversation) => {
                if (conversation.id !== activeConversationId) {
                    return conversation;
                }
                return {
                    ...conversation,
                    messages: [
                        ...conversation.messages,
                        userMessage,
                        {
                            id: botMessageId,
                            sender: Sender.Bot,
                            text: '',
                            isProcessing: true,
                            timestamp: timestamp + 1,
                        },
                    ],
                    timestamp,
                };
            })
        );

        const buildResponse = async () => {
            try {
                let aiResponseText = 'AI responses are disabled.';
                let responseData: BotResponseData | undefined;
                let completionResult: ChatCompletion | undefined;

                if (isAiConversationEnabled) {
                    completionResult = await chatProvider.generateReply(
                        [...historySnapshot, userMessage],
                        {
                            conversationId: activeConversationId ?? userMessage.id,
                            dryRun: isDryRun,
                            overrideCooldown: overrideRequested,
                            persona: selectedPersona,
                            tone: selectedTone,
                            acceptDisclaimer: signalDisclaimer.acknowledged,
                        },
                    );
                    aiResponseText = completionResult.text;
                    responseData = completionResult.data ?? cloneBotResponse();

                    setSignalDisclaimer((previous: SignalDisclaimerState) => {
                        const compliance = completionResult?.compliance;
                        if (!compliance) {
                            if (!previous.required && !previous.text) {
                                return previous;
                            }
                            const cleared: StoredGuardrailState['signalDisclaimer'] = {
                                text: undefined,
                                required: false,
                                acknowledged: previous.acknowledged,
                            };
                            if (activeConversationId) {
                                updateGuardrailState(activeConversationId, {
                                    signalDisclaimer: cleared,
                                });
                            }
                            return cleared;
                        }
                        const nextDisclaimer: StoredGuardrailState['signalDisclaimer'] = {
                            text: compliance.disclaimer,
                            required: Boolean(compliance.acknowledgementRequired),
                            acknowledged: Boolean(compliance.acknowledged),
                        };
                        if (activeConversationId) {
                            updateGuardrailState(activeConversationId, {
                                signalDisclaimer: nextDisclaimer,
                            });
                        }
                        return nextDisclaimer;
                    });
                } else {
                    setSignalDisclaimer((previous: SignalDisclaimerState) => (
                        previous.required || previous.text
                            ? { text: undefined, required: false, acknowledged: previous.acknowledged }
                            : previous
                    ));
                    if (activeConversationId) {
                        updateGuardrailState(activeConversationId, {
                            signalDisclaimer: {
                                text: undefined,
                                required: false,
                                acknowledged: signalDisclaimer.acknowledged,
                            },
                        });
                    }
                }

                const finalMessage: Message = {
                    id: botMessageId,
                    sender: Sender.Bot,
                    text: aiResponseText,
                    isProcessing: false,
                    timestamp: Date.now(),
                    data: responseData,
                    latencyMs: completionResult?.latencyMs,
                    warnings: completionResult?.warnings,
                    errors: completionResult?.errors,
                    compliance: completionResult?.compliance,
                    cached: completionResult?.cached,
                };

                setConversations((previous: Conversation[]) =>
                    previous.map((conversation: Conversation) => {
                        if (conversation.id !== activeConversationId) {
                            return conversation;
                        }
                        return {
                            ...conversation,
                            messages: conversation.messages.map((message: Message) =>
                                message.id === botMessageId ? finalMessage : message
                            ),
                            timestamp: Date.now(),
                        };
                    })
                );

                const nextStatus = isDryRun ? PlanStatus.Idle : responseData?.planStatus ?? PlanStatus.Idle;
                setCurrentPlanStatus(nextStatus);
                setCooldownActive(nextStatus === PlanStatus.Cooldown);
                if (activeConversationId) {
                    updateGuardrailState(activeConversationId, {
                        planStatus: nextStatus,
                        cooldownActive: nextStatus === PlanStatus.Cooldown,
                        guardrailAcknowledged,
                        signalDisclaimer: {
                            text: signalDisclaimer.text,
                            required: signalDisclaimer.required,
                            acknowledged: signalDisclaimer.acknowledged,
                        },
                    });
                }

                const completionErrors = (completionResult?.errors ?? []).filter(
                    (errorMessage): errorMessage is string => Boolean(errorMessage && errorMessage.trim()),
                );
                const cooldownError = completionErrors.find((errorMessage) =>
                    errorMessage.toLowerCase().includes('cooldown'),
                );
                const nonCooldownErrors = completionErrors.filter((errorMessage) => errorMessage !== cooldownError);

                if (nonCooldownErrors.length > 0) {
                    const classifiedTypes = nonCooldownErrors.map((errorMessage) => classifyCompletionErrorType(errorMessage));
                    let bannerType: ErrorBannerType = 'general';
                    if (classifiedTypes.includes('policy')) {
                        bannerType = 'policy';
                    } else if (classifiedTypes.includes('network')) {
                        bannerType = 'network';
                    }
                    setErrorBanner({
                        type: bannerType,
                        message: ERROR_BANNER_CONTENT[bannerType].description,
                        details: nonCooldownErrors,
                    });
                } else {
                    setErrorBanner(null);
                }

                if (cooldownError) {
                    setCooldownNotice(cooldownError);
                } else if (!isDryRun && nextStatus === PlanStatus.Cooldown) {
                    setCooldownNotice('Cooldown is active; acknowledge the risk or request an override to continue.');
                } else {
                    setCooldownNotice(null);
                }

                setOverrideRequested(false);
            } catch (error) {
                console.error('Failed to fetch AI response', error);
                const fallbackMessage: Message = {
                    id: botMessageId,
                    sender: Sender.Bot,
                    text: 'I am unable to respond right now. Please try again later.',
                    isProcessing: false,
                    timestamp: Date.now(),
                };

                setConversations((previous: Conversation[]) =>
                    previous.map((conversation: Conversation) => {
                        if (conversation.id !== activeConversationId) {
                            return conversation;
                        }
                        return {
                            ...conversation,
                            messages: conversation.messages.map((message: Message) =>
                                message.id === botMessageId ? fallbackMessage : message
                            ),
                            timestamp: Date.now(),
                        };
                    })
                );

                setCurrentPlanStatus(PlanStatus.Error);
                setCooldownActive(false);
                setCooldownNotice(null);
                setErrorBanner({
                    type: 'network',
                    message: ERROR_BANNER_CONTENT.network.description,
                    details: [error instanceof Error ? error.message : 'unknown error'],
                });
                lastLocalGuardrailAckUpdateRef.current = Date.now();
                console.log('ack_set_build_response_error', { conversationId: activeConversationId, value: false });
                setGuardrailAcknowledged(false);
                setOverrideRequested(false);
                if (activeConversationId) {
                    updateGuardrailState(activeConversationId, {
                        guardrailAcknowledged: false,
                        cooldownActive: false,
                        planStatus: PlanStatus.Error,
                    });
                }
            } finally {
                setIsLoading(false);
            }
        };

        buildResponse();
    }, [
        input,
        isLoading,
        activeConversation,
        activeConversationId,
        isDryRun,
        isAiConversationEnabled,
        chatProvider,
        setConversations,
        overrideRequested,
        signalDisclaimer,
        guardrailAcknowledged,
        selectedPersona,
        selectedTone,
        updateGuardrailState,
    ]);

    return (
        <>
            <div className="flex-1 overflow-y-auto p-4 md:p-6 scrollbar-thin">
                <div className="max-w-4xl mx-auto">
                    {!activeConversation ? (
                        <div className="text-center mt-24">
                            <CompassIcon className="w-16 h-16 mx-auto text-indigo-300" />
                            <h1 className="mt-4 text-4xl font-bold text-gray-800 dark:text-gray-100">How can I help today?</h1>
                            <p className="mt-2 text-gray-500">Start a new conversation or pick one from your recent history.</p>
                        </div>
                    ) : (
                        <div className="space-y-6">
                            {errorBanner && (() => {
                                const bannerType: ErrorBannerType = errorBanner.type;
                                const content = ERROR_BANNER_CONTENT[bannerType];
                                return (
                                    <div className={content.container} role="alert">
                                        <div className="flex items-start gap-3">
                                            <AlertTriangleIcon className={`mt-0.5 h-5 w-5 flex-shrink-0 ${content.icon}`} />
                                            <div className="space-y-2">
                                                <div>
                                                    <p className="font-semibold">{content.title}</p>
                                                    <p>{content.description}</p>
                                                </div>
                                                {errorBanner.details && errorBanner.details.length > 0 && (
                                                    <ul className="list-disc list-inside space-y-1 text-xs rtl:list-outside">
                                                        {errorBanner.details.map((detail: string, index: number) => (
                                                            <li key={`error-detail-${index}`}>{detail}</li>
                                                        ))}
                                                    </ul>
                                                )}
                                            </div>
                                        </div>
                                    </div>
                                );
                            })()}
                            {cooldownNotice && (
                                <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-800 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-100">
                                    <div className="flex items-start gap-3">
                                        <AlertTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0" />
                                        <div>
                                            <p className="font-semibold">Cooldown alert</p>
                                            <p>{cooldownNotice}</p>
                                        </div>
                                    </div>
                                </div>
                            )}
                            <div className="rounded-lg border border-gray-200 bg-white/60 px-4 py-3 text-sm shadow-sm dark:border-gray-700 dark:bg-gray-800/50">
                                <div className="flex flex-wrap items-start justify-between gap-3">
                                    <div className="space-y-1">
                                        <h2 className="text-base font-semibold text-gray-800 dark:text-gray-100">
                                            {conversationTitle}
                                        </h2>
                                        {conversationUpdatedLabel && (
                                            <p className="text-xs text-gray-500 dark:text-gray-400">
                                                Last updated: {conversationUpdatedLabel}
                                            </p>
                                        )}
                                    </div>
                                    <div className="flex flex-wrap items-center gap-2">
                                        <PlanStatusDisplay status={currentPlanStatus} />
                                        {cooldownActive && (
                                            <span
                                                data-testid="conversation-cooldown-badge"
                                                className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-700 dark:bg-amber-900/40 dark:text-amber-100"
                                            >
                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                <span>Cooldown active</span>
                                            </span>
                                        )}
                                        {signalDisclaimer.required && (
                                            <span
                                                data-testid="conversation-disclaimer-badge"
                                                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                                                    signalDisclaimer.acknowledged
                                                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-100'
                                                        : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-100'
                                                }`}
                                            >
                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                <span>{signalDisclaimer.acknowledged ? 'Acknowledged' : 'Requires acknowledgement'}</span>
                                            </span>
                                        )}
                                        {signalDisclaimer.required && !signalDisclaimer.acknowledged && (
                                            <button
                                                type="button"
                                                data-testid="conversation-disclaimer-cta"
                                                onClick={() => setDisclaimerModalOpen(true)}
                                                className="inline-flex items-center gap-1 rounded-full border border-amber-400 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700 transition hover:bg-amber-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 focus-visible:ring-offset-2 dark:border-amber-600 dark:bg-amber-900/30 dark:text-amber-100 dark:hover:bg-amber-900/50"
                                            >
                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                <span>View acknowledgement</span>
                                            </button>
                                        )}
                                        {headerLatencyMs !== null && (
                                            <span
                                                data-testid="conversation-latency-badge"
                                                className="inline-flex items-center gap-1 rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-100"
                                            >
                                                <span className="font-semibold">LAT</span>
                                                <span>Response time: {headerLatencyMs} ms</span>
                                            </span>
                                        )}
                                        {headerWarningCount > 0 && (
                                            <span
                                                data-testid="conversation-warning-badge"
                                                className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-700 dark:bg-amber-900/40 dark:text-amber-100"
                                            >
                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                <span>{headerWarningCount} warnings</span>
                                            </span>
                                        )}
                                        {headerErrorCount > 0 && (
                                            <span
                                                data-testid="conversation-error-badge"
                                                className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-700 dark:bg-red-900/40 dark:text-red-100"
                                            >
                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                <span>{headerErrorCount} errors</span>
                                            </span>
                                        )}
                                        {isHeaderCached && (
                                            <span
                                                data-testid="conversation-cache-badge"
                                                className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-semibold text-gray-700 dark:bg-gray-700 dark:text-gray-200"
                                            >
                                                <span className="font-semibold">CACHE</span>
                                                <span>Cached response</span>
                                            </span>
                                        )}
                                    </div>
                                </div>
                            </div>
                            {activeConversation.messages.map(msg => (
                                <div key={msg.id} className={`flex items-start gap-4 ${msg.sender === Sender.User ? 'justify-end' : 'justify-start'}`}>
                                    {msg.sender === Sender.Bot && <div className="w-8 h-8 rounded-full bg-indigo-500 flex-shrink-0" />}
                                    <div className={`max-w-2xl w-full space-y-3 ${msg.sender === Sender.User ? 'text-right' : 'text-left'}`}>
                                        {msg.sender === Sender.Bot && (() => {
                                            const latency = typeof msg.latencyMs === 'number' && !Number.isNaN(msg.latencyMs) ? `${Math.round(msg.latencyMs)} ms` : null;
                                            const warningCount = Array.isArray(msg.warnings) ? msg.warnings.length : 0;
                                            const showCached = Boolean(msg.cached);
                                            if (!latency && warningCount === 0 && !showCached) {
                                                return null;
                                            }
                                            return (
                                                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500 dark:text-gray-300">
                                                    <div className="flex flex-wrap items-center gap-2">
                                                        {latency && (
                                                            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-100 px-2 py-0.5 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-100">
                                                                <span className="font-semibold">LAT</span>
                                                                <span>Response time: {latency}</span>
                                                            </span>
                                                        )}
                                                        {warningCount > 0 && (
                                                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-amber-700 dark:bg-amber-900/40 dark:text-amber-100">
                                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                                <span>{warningCount} warnings</span>
                                                            </span>
                                                        )}
                                                    </div>
                                                    {showCached && (
                                                        <span className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2 py-0.5 text-gray-600 dark:bg-gray-700 dark:text-gray-200">
                                                            <span className="font-semibold">CACHE</span>
                                                            <span>Cached response</span>
                                                        </span>
                                                    )}
                                                </div>
                                            );
                                        })()}
                                        <div className={`px-4 py-3 rounded-2xl ${msg.sender === Sender.User ? 'bg-indigo-500 text-white rounded-br-none rtl:rounded-bl-none rtl:rounded-br-2xl' : 'bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-100 rounded-bl-none rtl:rounded-br-none rtl:rounded-bl-2xl'}`}>
                                            {msg.isProcessing ? ( <div className="flex items-center space-x-2 rtl:space-x-reverse"> <span className="h-2 w-2 bg-indigo-300 rounded-full animate-bounce [animation-delay:-0.3s]"></span> <span className="h-2 w-2 bg-indigo-300 rounded-full animate-bounce [animation-delay:-0.15s]"></span> <span className="h-2 w-2 bg-indigo-300 rounded-full animate-bounce"></span> </div> ) : <p className="whitespace-pre-wrap">{msg.text}</p>}
                                        </div>
                                        {msg.sender === Sender.Bot && (
                                            <>
                                                {(() => {
                                                    const hasWarnings = Array.isArray(msg.warnings) && msg.warnings.length > 0;
                                                    const hasErrors = Array.isArray(msg.errors) && msg.errors.length > 0;
                                                    const hasCompliance = Boolean(msg.compliance?.disclaimer || msg.compliance?.acknowledgementRequired);
                                                    if (!hasWarnings && !hasErrors && !hasCompliance) {
                                                        return null;
                                                    }
                                                    return (
                                                        <div className="space-y-2 text-xs text-left rtl:text-right">
                                                            {hasWarnings && (
                                                                <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-100">
                                                                    <p className="font-semibold mb-1">Service warnings</p>
                                                                    <ul className="space-y-1 list-disc list-inside rtl:list-outside">
                                                                        {msg.warnings?.map((warning, index) => (
                                                                            <li key={`warning-${msg.id}-${index}`}>{warning}</li>
                                                                        ))}
                                                                    </ul>
                                                                </div>
                                                            )}
                                                            {hasErrors && (
                                                                <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-900 dark:border-red-700 dark:bg-red-950/60 dark:text-red-100">
                                                                    <p className="font-semibold mb-1">Reported errors</p>
                                                                    <ul className="space-y-1 list-disc list-inside rtl:list-outside">
                                                                        {msg.errors?.map((error, index) => (
                                                                            <li key={`error-${msg.id}-${index}`}>{error}</li>
                                                                        ))}
                                                                    </ul>
                                                                </div>
                                                            )}
                                                            {hasCompliance && (
                                                                <div className="rounded-lg border border-indigo-300 bg-indigo-50 p-3 text-indigo-900 dark:border-indigo-700 dark:bg-indigo-950/40 dark:text-indigo-100">
                                                                    <p className="font-semibold mb-1">Compliance status</p>
                                                                    <div className="space-y-1">
                                                                        {msg.compliance?.disclaimer && <p>{msg.compliance.disclaimer}</p>}
                                                                        {msg.compliance?.acknowledgementRequired && (
                                                                            <span className="inline-flex items-center rounded-full bg-indigo-100 px-2.5 py-0.5 text-[0.7rem] font-semibold text-indigo-700 dark:bg-indigo-800/60 dark:text-indigo-100">
                                                                                {msg.compliance.acknowledged ? 'Acknowledged' : 'Awaiting acknowledgement'}
                                                                            </span>
                                                                        )}
                                                                    </div>
                                                                </div>
                                                            )}
                                                        </div>
                                                    );
                                                })()}
                                                {msg.data && (
                                                    <ErrorBoundary fallback={messageCardsErrorFallback}>
                                                        <Suspense fallback={messageCardsFallback}>
                                                            <MessageCards
                                                                data={msg.data}
                                                                messageTimestamp={msg.timestamp}
                                                                currentPlanStatus={currentPlanStatus}
                                                                cooldownActive={cooldownActive}
                                                                guardrailAcknowledged={guardrailAcknowledged}
                                                                overrideRequested={overrideRequested}
                                                                isDryRun={isDryRun}
                                                                guardrailHistory={guardrailHistory}
                                                                historyFetchedAt={guardrailHistoryFetchedAt}
                                                                isHistoryLoading={isHistoryLoading}
                                                                historyError={historyError}
                                                                onAcknowledgeChange={handleGuardrailAcknowledge}
                                                                onRequestOverride={handleGuardrailOverride}
                                                                onRefreshHistory={handleRefreshGuardrailHistory}
                                                            />
                                                        </Suspense>
                                                    </ErrorBoundary>
                                                )}
                                            </>
                                        )}
                                    </div>
                                     {msg.sender === Sender.User && <div className="w-8 h-8 rounded-full bg-gray-500 flex-shrink-0 flex items-center justify-center text-white"> <UserIcon className="w-5 h-5"/> </div>}
                                </div>
                            ))}
                             <div ref={chatEndRef} />
                        </div>
                    )}
                </div>
            </div>
            {/* Message Input */}
            <div className="p-4 md:p-6 border-t border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
                <div className="max-w-4xl mx-auto">
                    {signalDisclaimer.required && !signalDisclaimer.acknowledged && (
                        <div className="mb-4 rounded-lg border border-amber-400 bg-amber-50 p-4 text-sm text-amber-800 dark:border-amber-600 dark:bg-amber-950 dark:text-amber-100">
                            <p className="mb-3">{signalDisclaimer.text ?? 'To continue, please confirm the signal disclaimer first.'}</p>
                            <div className="flex flex-wrap items-center justify-between gap-3">
                                {!isDryRun && (
                                    <span className="text-xs text-amber-700 dark:text-amber-200">
                                        Execution remains blocked until this acknowledgement is confirmed.
                                    </span>
                                )}
                                <button
                                    type="button"
                                    onClick={handleAcceptSignalDisclaimer}
                                    className="rounded-md bg-amber-500 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-amber-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400 focus-visible:ring-offset-2"
                                    aria-label="Acknowledge signal disclaimer"
                                >
                                    I acknowledge
                                </button>
                            </div>
                        </div>
                    )}
                    <div className="flex items-center justify-center gap-4 mb-3 flex-wrap">
                        <Switch label="AI conversation" enabled={isAiConversationEnabled} onChange={setAiConversationEnabled} />
                        <Switch label={isDryRun ? 'Dry-Run' : 'Execute plan'} enabled={!isDryRun} onChange={(value: boolean) => setDryRun(!value)} />
                        <label className="flex flex-col text-xs text-gray-600 dark:text-gray-200">
                            <span className="mb-1 font-medium">Persona</span>
                            <select
                                value={selectedPersona}
                                onChange={(event: React.ChangeEvent<HTMLSelectElement>) => {
                                    const nextValue = event.target.value;
                                    const fallbackValue = DEFAULT_CHAT_PREFERENCES.selectedPersona;
                                    const isValidPersona = PERSONA_OPTIONS.some((option) => option.value === nextValue);
                                    setSelectedPersona(isValidPersona ? nextValue : fallbackValue);
                                }}
                                className="rounded-md border border-gray-300 bg-white px-3 py-1 text-sm shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-300 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
                                aria-label="Select persona"
                            >
                                {PERSONA_OPTIONS.map((option) => (
                                    <option key={option.value} value={option.value}>
                                        {option.label}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label className="flex flex-col text-xs text-gray-600 dark:text-gray-200">
                            <span className="mb-1 font-medium">Response tone</span>
                            <select
                                value={selectedTone}
                                onChange={(event: React.ChangeEvent<HTMLSelectElement>) => {
                                    const nextValue = event.target.value;
                                    const fallbackValue = DEFAULT_CHAT_PREFERENCES.selectedTone;
                                    const isValidTone = TONE_OPTIONS.some((option) => option.value === nextValue);
                                    setSelectedTone(isValidTone ? nextValue : fallbackValue);
                                }}
                                className="rounded-md border border-gray-300 bg-white px-3 py-1 text-sm shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-300 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
                                aria-label="Select response tone"
                            >
                                {TONE_OPTIONS.map((option) => (
                                    <option key={option.value} value={option.value}>
                                        {option.label}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <button
                            type="button"
                            onClick={() => setDisclaimerModalOpen(true)}
                            className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white px-4 py-1.5 text-xs font-medium text-indigo-600 transition hover:bg-indigo-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 dark:border-indigo-700 dark:bg-transparent dark:text-indigo-200 dark:hover:bg-indigo-900/30"
                            aria-label="Manage compliance acknowledgements"
                        >
                            <AlertTriangleIcon className="h-4 w-4" />
                            <span>Acknowledgements</span>
                            <span className={`rounded-full px-2 py-0.5 text-[0.65rem] font-semibold ${signalDisclaimer.acknowledged ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-100' : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-100'}`}>
                                {signalDisclaimer.acknowledged ? 'Acknowledged' : 'Pending'}
                            </span>
                        </button>
                        <div className="text-xs font-medium px-2.5 py-1 rounded-full inline-block bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200">
                            Execution status: {isLoading ? PlanStatus.InProgress : (currentPlanStatus || PlanStatus.Idle)}
                        </div>
                    </div>
                    <div className="relative">
                        <textarea
                            value={input}
                            onChange={(e) => setInput(e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSendMessage(); } }}
                            placeholder="Ask anything..."
                            className="w-full py-3 pr-28 rtl:pl-28 rtl:pr-12 pl-12 bg-gray-100 dark:bg-gray-700 border-transparent rounded-full focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition resize-none"
                            rows={1}
                            disabled={!activeConversation}
                        />
                        <div className="absolute top-1/2 -translate-y-1/2 right-4 rtl:left-4 rtl:right-auto flex items-center space-x-2 rtl:space-x-reverse">
                             <button className="text-gray-500 hover:text-indigo-500"> <PlusIcon className="w-6 h-6" /> </button>
                            <button className="text-gray-500 hover:text-indigo-500"> <PaperclipIcon className="w-6 h-6" /> </button>
                        </div>
                         <div className="absolute top-1/2 -translate-y-1/2 left-4 rtl:right-4 rtl:left-auto flex items-center space-x-2 rtl:space-x-reverse">
                            <button className="text-gray-500 hover:text-indigo-500"> <MicIcon className="w-6 h-6" /> </button>
                            <button onClick={handleSendMessage} disabled={isLoading || !input.trim() || !activeConversation} className="bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 dark:disabled:bg-gray-600 text-white rounded-full p-2 transition-colors"> <SendIcon className="w-5 h-5"/> </button>
                        </div>
                    </div>
                </div>
            </div>
            {isDisclaimerModalOpen && (
                <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/50 p-4">
                    <div
                        role="dialog"
                        aria-modal="true"
                        className="w-full max-w-md rounded-xl bg-white shadow-xl transition dark:bg-gray-900"
                    >
                        <div className="flex items-center justify-between border-b border-gray-200 px-5 py-3 dark:border-gray-700">
                            <h2 className="text-base font-semibold text-gray-800 dark:text-gray-100">Manage compliance acknowledgements</h2>
                            <button
                                type="button"
                                onClick={() => setDisclaimerModalOpen(false)}
                                className="rounded-full p-1 text-gray-500 transition hover:bg-gray-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 dark:text-gray-300 dark:hover:bg-gray-700"
                                aria-label="Close acknowledgement dialog"
                            >
                                X
                            </button>
                        </div>
                        <div className="space-y-4 px-5 py-6 text-sm text-gray-700 dark:text-gray-200">
                            {signalDisclaimer.text ? (
                                <p className="leading-relaxed whitespace-pre-wrap">{signalDisclaimer.text}</p>
                            ) : (
                                <p className="leading-relaxed text-gray-500 dark:text-gray-400">No active acknowledgement has been received from the backend yet.</p>
                            )}
                            {signalDisclaimer.required && (
                                <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-amber-800 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-100">
                                    Live plan execution remains paused until this acknowledgement is completed.
                                </p>
                            )}
                            <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
                                <button
                                    type="button"
                                    onClick={() => handleGuardrailAcknowledge(false)}
                                    disabled={!signalDisclaimer.acknowledged}
                                    className="rounded-md border border-gray-300 px-4 py-2 text-xs font-medium text-gray-600 transition hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-60 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-gray-700"
                                >
                                    Revoke acknowledgement
                                </button>
                                <button
                                    type="button"
                                    onClick={() => handleGuardrailAcknowledge(true)}
                                    disabled={signalDisclaimer.acknowledged && !signalDisclaimer.required}
                                    className="rounded-md bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-indigo-300 dark:disabled:bg-indigo-900/40"
                                >
                                    Confirm acknowledgement
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </>
    );
};
