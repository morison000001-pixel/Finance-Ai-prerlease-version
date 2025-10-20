import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Message, Sender, PlanStatus, BotResponseData, Conversation, type GuardrailAuditEventType } from '../types';
import { PlusIcon, SendIcon, MicIcon, PaperclipIcon, CompassIcon, UserIcon, AlertTriangleIcon } from './icons';
import { DownloadCard, FusionSignalCard, GuardrailCard, MarketAICard, MetricsCard, PlanSummaryCard, PsychologyAICard } from './cards';
import { Switch } from './common/Switch';
import { PlanStatusDisplay } from './common/PlanStatusDisplay';
import { useChatContext } from '../contexts/ChatContext';
import { cloneBotResponse } from '../mocks/chatMocks';
import { guardrailApi } from '../services/guardrailService';
import { auditApi } from '../services/auditService';
import type { ChatCompletion } from '../services/chatProvider';

const PERSONA_OPTIONS = [
    { value: 'advisor_balanced', label: 'مشاور متعادل' },
    { value: 'advisor_aggressive', label: 'مشاور تهاجمی' },
    { value: 'advisor_defensive', label: 'مشاور محافظه‌کار' },
];

const TONE_OPTIONS = [
    { value: 'balanced', label: 'متعادل' },
    { value: 'optimistic', label: 'امیدوارانه' },
    { value: 'cautious', label: 'محتاطانه' },
];

export const GUARDRAIL_STORAGE_KEY = 'gemini-copilot.guardrail-state';

type StoredGuardrailState = {
    guardrailAcknowledged: boolean;
    signalDisclaimer: {
        text?: string;
        required: boolean;
        acknowledged: boolean;
    };
    planStatus?: PlanStatus;
    cooldownActive?: boolean;
    updatedAt: number;
};

const loadGuardrailState = (conversationId: string): StoredGuardrailState | null => {
    if (typeof window === 'undefined') {
        return null;
    }
    try {
        const raw = window.localStorage.getItem(GUARDRAIL_STORAGE_KEY);
        if (!raw) {
            return null;
        }
        const parsed = JSON.parse(raw) as Record<string, StoredGuardrailState>;
        return parsed[conversationId] ?? null;
    } catch (error) {
        console.warn('Failed to read guardrail state from storage', error);
        return null;
    }
};

const persistGuardrailState = (conversationId: string, updates: Partial<StoredGuardrailState>) => {
    if (typeof window === 'undefined') {
        return;
    }
    try {
    const raw = window.localStorage.getItem(GUARDRAIL_STORAGE_KEY);
        const parsed: Record<string, StoredGuardrailState> = raw ? JSON.parse(raw) : {};
        const previous = parsed[conversationId];
        const next: StoredGuardrailState = {
            guardrailAcknowledged: updates.guardrailAcknowledged ?? previous?.guardrailAcknowledged ?? false,
            signalDisclaimer: {
                text: updates.signalDisclaimer?.text ?? previous?.signalDisclaimer?.text,
                required: updates.signalDisclaimer?.required ?? previous?.signalDisclaimer?.required ?? false,
                acknowledged: updates.signalDisclaimer?.acknowledged ?? previous?.signalDisclaimer?.acknowledged ?? false,
            },
            planStatus: updates.planStatus ?? previous?.planStatus,
            cooldownActive: updates.cooldownActive ?? previous?.cooldownActive,
            updatedAt: Date.now(),
        };
        parsed[conversationId] = next;
    window.localStorage.setItem(GUARDRAIL_STORAGE_KEY, JSON.stringify(parsed));
    } catch (error) {
        console.warn('Failed to persist guardrail state to storage', error);
    }
};

export const ChatInterface: React.FC = () => {

    const {
        activeConversation,
        activeConversationId,
        setConversations,
        chatProvider,
    } = useChatContext();
    const [input, setInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);

    // Settings States
    const [isAiConversationEnabled, setAiConversationEnabled] = useState(true);
    const [isDryRun, setDryRun] = useState(true);
    const [currentPlanStatus, setCurrentPlanStatus] = useState<PlanStatus>(PlanStatus.Idle);
    const [guardrailAcknowledged, setGuardrailAcknowledged] = useState(false);
    const [overrideRequested, setOverrideRequested] = useState(false);
    const [cooldownActive, setCooldownActive] = useState(false);
    const [globalError, setGlobalError] = useState<string | null>(null);
    const [cooldownNotice, setCooldownNotice] = useState<string | null>(null);
    const [isDisclaimerModalOpen, setDisclaimerModalOpen] = useState(false);
    const [selectedPersona, setSelectedPersona] = useState<string>(PERSONA_OPTIONS[0]?.value ?? 'advisor_balanced');
    const [selectedTone, setSelectedTone] = useState<string>(TONE_OPTIONS[0]?.value ?? 'balanced');
    const [signalDisclaimer, setSignalDisclaimer] = useState<{ text?: string; required: boolean; acknowledged: boolean }>(
        {
            text: undefined,
            required: false,
            acknowledged: false,
        },
    );
    const previousPlanStatusRef = useRef<PlanStatus>(PlanStatus.Idle);

    const chatEndRef = useRef<HTMLDivElement>(null);
    const recordGuardrailAudit = useCallback(
        (conversationId: string, eventType: GuardrailAuditEventType, payload?: Record<string, unknown>) => {
            auditApi
                .recordGuardrailEvent({
                    conversationId,
                    eventType,
                    timestamp: Date.now(),
                    payload,
                })
                .catch((error) => {
                    console.warn('Failed to record guardrail audit event', error);
                });
        },
        [],
    );
    
    const scrollToBottom = () => { chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }); };
    useEffect(() => { scrollToBottom(); }, [activeConversation?.messages]);
    useEffect(() => {
        previousPlanStatusRef.current = currentPlanStatus;
    }, [currentPlanStatus]);

    useEffect(() => {
        setSignalDisclaimer({ text: undefined, required: false, acknowledged: false });
        setGlobalError(null);
        setCooldownNotice(null);
        setDisclaimerModalOpen(false);
        setSelectedPersona(PERSONA_OPTIONS[0]?.value ?? 'advisor_balanced');
        setSelectedTone(TONE_OPTIONS[0]?.value ?? 'balanced');
        if (activeConversationId) {
            const stored = loadGuardrailState(activeConversationId);
            if (stored) {
                setSignalDisclaimer({
                    text: stored.signalDisclaimer.text,
                    required: stored.signalDisclaimer.required,
                    acknowledged: stored.signalDisclaimer.acknowledged,
                });
                setGuardrailAcknowledged(stored.guardrailAcknowledged);
                setCooldownActive(Boolean(stored.cooldownActive));
                setCurrentPlanStatus(stored.planStatus ?? PlanStatus.Idle);
            }
        } else {
            setGuardrailAcknowledged(false);
            setCooldownActive(false);
        }
    }, [activeConversationId]);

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
            setGuardrailAcknowledged(false);
            setOverrideRequested(false);
            setCooldownActive(false);
            setCurrentPlanStatus(PlanStatus.Idle);
            return;
        }

        let isCancelled = false;
        guardrailApi
            .fetchStatus(activeConversationId)
            .then((status) => {
                if (isCancelled) {
                    return;
                }
                setGuardrailAcknowledged(status.acknowledged);
                setCooldownActive(status.cooldownActive);
                setOverrideRequested(false);
                setCurrentPlanStatus(status.status ?? PlanStatus.Idle);
                persistGuardrailState(activeConversationId, {
                    guardrailAcknowledged: status.acknowledged,
                    cooldownActive: status.cooldownActive,
                    planStatus: status.status ?? PlanStatus.Idle,
                });
            })
            .catch((error) => {
                console.warn('Failed to fetch guardrail status; continuing with local state.', error);
                if (!isCancelled) {
                    setGuardrailAcknowledged(false);
                    setCooldownActive(false);
                    setOverrideRequested(false);
                    persistGuardrailState(activeConversationId, {
                        guardrailAcknowledged: false,
                        cooldownActive: false,
                    });
                }
            });

        return () => {
            isCancelled = true;
        };
    }, [activeConversationId, setCurrentPlanStatus]);

    const handleGuardrailAcknowledge = useCallback(
        (value: boolean) => {
            if (!activeConversationId) {
                setGuardrailAcknowledged(value);
                if (!value) {
                    setOverrideRequested(false);
                }
                setDisclaimerModalOpen(false);
                return;
            }

            const previousValue = guardrailAcknowledged;
            const conversationId = activeConversationId;
            setGuardrailAcknowledged(value);
            setDisclaimerModalOpen(false);
            persistGuardrailState(conversationId, {
                guardrailAcknowledged: value,
                signalDisclaimer: {
                    text: signalDisclaimer.text,
                    required: signalDisclaimer.required,
                    acknowledged: signalDisclaimer.acknowledged,
                },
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
                    setGuardrailAcknowledged(previousValue);
                    persistGuardrailState(conversationId, {
                        guardrailAcknowledged: previousValue,
                    });
                });
        },
        [activeConversationId, guardrailAcknowledged, signalDisclaimer, recordGuardrailAudit],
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
                recordGuardrailAudit(conversationId, 'override_failed', {
                    message: error instanceof Error ? error.message : 'unknown failure',
                });
            });
    }, [activeConversationId, guardrailAcknowledged, isDryRun, recordGuardrailAudit]);

    const handleAcceptSignalDisclaimer = useCallback(() => {
        setSignalDisclaimer((previous) => ({
            text: previous.text,
            required: previous.required,
            acknowledged: true,
        }));
        if (!activeConversationId || signalDisclaimer.acknowledged) {
            return;
        }
        persistGuardrailState(activeConversationId, {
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
    }, [activeConversationId, recordGuardrailAudit, signalDisclaimer]);
    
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
        setGlobalError(null);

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
                let aiResponseText = 'پاسخ هوشمند غیرفعال است.';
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

                    setSignalDisclaimer((previous) => {
                        const compliance = completionResult?.compliance;
                        if (!compliance) {
                            if (!previous.required && !previous.text) {
                                return previous;
                            }
                            return {
                                text: undefined,
                                required: false,
                                acknowledged: previous.acknowledged,
                            };
                        }
                        persistGuardrailState(activeConversationId ?? userMessage.id, {
                            signalDisclaimer: {
                                text: compliance.disclaimer,
                                required: Boolean(compliance.acknowledgementRequired),
                                acknowledged: Boolean(compliance.acknowledged),
                            },
                        });
                        return {
                            text: compliance.disclaimer,
                            required: Boolean(compliance.acknowledgementRequired),
                            acknowledged: Boolean(compliance.acknowledged),
                        };
                    });
                } else {
                    setSignalDisclaimer((previous) => (
                        previous.required || previous.text
                            ? { text: undefined, required: false, acknowledged: previous.acknowledged }
                            : previous
                    ));
                    if (activeConversationId) {
                        persistGuardrailState(activeConversationId, {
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

                const completionErrors = completionResult?.errors ?? [];
                const cooldownError = completionErrors.find((errorMessage) =>
                    (errorMessage ?? '').toLowerCase().includes('cooldown'),
                );
                if (completionErrors.length > 0 && !cooldownError) {
                    setGlobalError(completionErrors.join(' '));
                }
                if (cooldownError) {
                    setCooldownNotice(cooldownError);
                    setGlobalError(null);
                }

                const nextStatus = isDryRun ? PlanStatus.Idle : responseData?.planStatus ?? PlanStatus.Idle;
                setCurrentPlanStatus(nextStatus);
                setCooldownActive(nextStatus === PlanStatus.Cooldown);
                if (activeConversationId) {
                    persistGuardrailState(activeConversationId, {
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
                if (!cooldownError) {
                    if (!isDryRun && nextStatus === PlanStatus.Cooldown) {
                        setCooldownNotice('کول‌داون فعال است؛ برای ادامه باید تایید یا Override انجام شود.');
                    } else {
                        setCooldownNotice(null);
                    }
                }
                if (completionErrors.length === 0) {
                    setGlobalError(null);
                }
                setGuardrailAcknowledged(false);
                setOverrideRequested(false);
            } catch (error) {
                console.error('Failed to fetch AI response', error);
                const fallbackMessage: Message = {
                    id: botMessageId,
                    sender: Sender.Bot,
                    text: 'متاسفانه در حال حاضر قادر به پاسخ‌گویی نیستم. لطفا بعدا تلاش کنید.',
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
                setGlobalError('ارتباط با سرویس پاسخگو نبود؛ لطفا پس از چند لحظه دوباره تلاش کنید.');
                setGuardrailAcknowledged(false);
                setOverrideRequested(false);
                if (activeConversationId) {
                    persistGuardrailState(activeConversationId, {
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
    ]);

    return (
        <>
            <div className="flex-1 overflow-y-auto p-4 md:p-6 scrollbar-thin">
                <div className="max-w-4xl mx-auto">
                    {!activeConversation ? (
                        <div className="text-center mt-24">
                            <CompassIcon className="w-16 h-16 mx-auto text-indigo-300" />
                            <h1 className="mt-4 text-4xl font-bold text-gray-800 dark:text-gray-100">چه کمکی می‌توانم بکنم؟</h1>
                            <p className="mt-2 text-gray-500">برای شروع، یک مکالمه جدید ایجاد کنید یا یکی از تاریخچه انتخاب کنید.</p>
                        </div>
                    ) : (
                        <div className="space-y-6">
                            {globalError && (
                                <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-700 dark:bg-red-950/60 dark:text-red-100">
                                    <div className="flex items-start gap-3">
                                        <AlertTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0" />
                                        <div>
                                            <p className="font-semibold">خطای سرویس</p>
                                            <p>{globalError}</p>
                                        </div>
                                    </div>
                                </div>
                            )}
                            {cooldownNotice && (
                                <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-800 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-100">
                                    <div className="flex items-start gap-3">
                                        <AlertTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0" />
                                        <div>
                                            <p className="font-semibold">هشدار کول‌داون</p>
                                            <p>{cooldownNotice}</p>
                                        </div>
                                    </div>
                                </div>
                            )}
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
                                                                <span>زمان پاسخ: {latency}</span>
                                                            </span>
                                                        )}
                                                        {warningCount > 0 && (
                                                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-amber-700 dark:bg-amber-900/40 dark:text-amber-100">
                                                                <AlertTriangleIcon className="h-3 w-3" aria-hidden="true" />
                                                                <span>{warningCount} هشدار</span>
                                                            </span>
                                                        )}
                                                    </div>
                                                    {showCached && (
                                                        <span className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2 py-0.5 text-gray-600 dark:bg-gray-700 dark:text-gray-200">
                                                            <span className="font-semibold">CACHE</span>
                                                            <span>پاسخ کش‌شده</span>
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
                                                                    <p className="font-semibold mb-1">هشدارهای سرویس</p>
                                                                    <ul className="space-y-1 list-disc list-inside rtl:list-outside">
                                                                        {msg.warnings?.map((warning, index) => (
                                                                            <li key={`warning-${msg.id}-${index}`}>{warning}</li>
                                                                        ))}
                                                                    </ul>
                                                                </div>
                                                            )}
                                                            {hasErrors && (
                                                                <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-900 dark:border-red-700 dark:bg-red-950/60 dark:text-red-100">
                                                                    <p className="font-semibold mb-1">خطاهای گزارش‌شده</p>
                                                                    <ul className="space-y-1 list-disc list-inside rtl:list-outside">
                                                                        {msg.errors?.map((error, index) => (
                                                                            <li key={`error-${msg.id}-${index}`}>{error}</li>
                                                                        ))}
                                                                    </ul>
                                                                </div>
                                                            )}
                                                            {hasCompliance && (
                                                                <div className="rounded-lg border border-indigo-300 bg-indigo-50 p-3 text-indigo-900 dark:border-indigo-700 dark:bg-indigo-950/40 dark:text-indigo-100">
                                                                    <p className="font-semibold mb-1">وضعیت کامپلاینس</p>
                                                                    <div className="space-y-1">
                                                                        {msg.compliance?.disclaimer && <p>{msg.compliance.disclaimer}</p>}
                                                                        {msg.compliance?.acknowledgementRequired && (
                                                                            <span className="inline-flex items-center rounded-full bg-indigo-100 px-2.5 py-0.5 text-[0.7rem] font-semibold text-indigo-700 dark:bg-indigo-800/60 dark:text-indigo-100">
                                                                                {msg.compliance.acknowledged ? 'تایید شد' : 'در انتظار تایید'}
                                                                            </span>
                                                                        )}
                                                                    </div>
                                                                </div>
                                                            )}
                                                        </div>
                                                    );
                                                })()}
                                                {msg.data && (
                                                    <>
                                                        <div className="text-left rtl:text-right text-xs text-gray-500 dark:text-gray-400 flex items-center justify-between">
                                                            <span>
                                                                آخرین آپدیت: {new Date(msg.timestamp).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' })}
                                                            </span>
                                                            {msg.data.planStatus && msg.data.planStatus !== PlanStatus.Idle && (
                                                                <PlanStatusDisplay status={msg.data.planStatus} />
                                                            )}
                                                        </div>
                                                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-left rtl:text-right">
                                                            {msg.data.metrics && <MetricsCard data={msg.data.metrics} />}
                                                            {msg.data.planSummary && <PlanSummaryCard data={msg.data.planSummary} />}
                                                            {msg.data.psychologyAI && <PsychologyAICard data={msg.data.psychologyAI} />}
                                                            {msg.data.marketAI && <MarketAICard data={msg.data.marketAI} />}
                                                            {msg.data.fusionSignal && <FusionSignalCard data={msg.data.fusionSignal} />}
                                                            {msg.data.downloads && msg.data.downloads.length > 0 && <DownloadCard files={msg.data.downloads} />}
                                                            <div className="md:col-span-2">
                                                                {(() => {
                                                                    const statusForCard = msg.data?.planStatus ?? currentPlanStatus;
                                                                    const isCooldownActive = cooldownActive || statusForCard === PlanStatus.Cooldown;
                                                                    return (
                                                                        <GuardrailCard
                                                                            status={statusForCard}
                                                                            acknowledged={guardrailAcknowledged}
                                                                            cooldownActive={isCooldownActive}
                                                                            overrideRequested={overrideRequested}
                                                                            disableOverride={!guardrailAcknowledged || isDryRun}
                                                                            onAcknowledgeChange={handleGuardrailAcknowledge}
                                                                            onRequestOverride={handleGuardrailOverride}
                                                                        />
                                                                    );
                                                                })()}
                                                            </div>
                                                        </div>
                                                    </>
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
                            <p className="mb-3">{signalDisclaimer.text ?? 'برای ادامه، ابتدا مفاد سیگنال را تایید کنید.'}</p>
                            <div className="flex flex-wrap items-center justify-between gap-3">
                                {!isDryRun && (
                                    <span className="text-xs text-amber-700 dark:text-amber-200">
                                        تا زمانی که این اعلان تایید نشود، اجرای پلن انجام نمی‌شود.
                                    </span>
                                )}
                                <button
                                    type="button"
                                    onClick={handleAcceptSignalDisclaimer}
                                    className="rounded-md bg-amber-500 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-amber-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400 focus-visible:ring-offset-2"
                                    aria-label="تایید مفاد سیگنال"
                                >
                                    تایید می‌کنم
                                </button>
                            </div>
                        </div>
                    )}
                    <div className="flex items-center justify-center gap-4 mb-3 flex-wrap">
                        <Switch label="گفت‌وگوی هوش مصنوعی" enabled={isAiConversationEnabled} onChange={setAiConversationEnabled} />
                        <Switch label={isDryRun ? 'Dry-Run' : 'اجرای پلن'} enabled={!isDryRun} onChange={(value: boolean) => setDryRun(!value)} />
                        <label className="flex flex-col text-xs text-gray-600 dark:text-gray-200">
                            <span className="mb-1 font-medium">پرسونا</span>
                            <select
                                value={selectedPersona}
                                onChange={(event) => setSelectedPersona(event.target.value)}
                                className="rounded-md border border-gray-300 bg-white px-3 py-1 text-sm shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-300 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
                                aria-label="انتخاب پرسونا"
                            >
                                {PERSONA_OPTIONS.map((option) => (
                                    <option key={option.value} value={option.value}>
                                        {option.label}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label className="flex flex-col text-xs text-gray-600 dark:text-gray-200">
                            <span className="mb-1 font-medium">لحن پاسخ</span>
                            <select
                                value={selectedTone}
                                onChange={(event) => setSelectedTone(event.target.value)}
                                className="rounded-md border border-gray-300 bg-white px-3 py-1 text-sm shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-300 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
                                aria-label="انتخاب لحن پاسخ"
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
                            aria-label="مدیریت تاییدیه‌های کامپلاینس"
                        >
                            <AlertTriangleIcon className="h-4 w-4" />
                            <span>تاییدیه‌ها</span>
                            <span className={`rounded-full px-2 py-0.5 text-[0.65rem] font-semibold ${signalDisclaimer.acknowledged ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-100' : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-100'}`}>
                                {signalDisclaimer.acknowledged ? 'تایید شده' : 'در انتظار' }
                            </span>
                        </button>
                        <div className="text-xs font-medium px-2.5 py-1 rounded-full inline-block bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200">
                            وضعیت اجرا: {isLoading ? PlanStatus.InProgress : (currentPlanStatus || PlanStatus.Idle)}
                        </div>
                    </div>
                    <div className="relative">
                        <textarea
                            value={input}
                            onChange={(e) => setInput(e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSendMessage(); } }}
                            placeholder="هرچیزی بپرسید..."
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
                            <h2 className="text-base font-semibold text-gray-800 dark:text-gray-100">مدیریت تاییدیه‌های کامپلاینس</h2>
                            <button
                                type="button"
                                onClick={() => setDisclaimerModalOpen(false)}
                                className="rounded-full p-1 text-gray-500 transition hover:bg-gray-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 dark:text-gray-300 dark:hover:bg-gray-700"
                                aria-label="بستن پنجره تاییدیه"
                            >
                                ✕
                            </button>
                        </div>
                        <div className="space-y-4 px-5 py-6 text-sm text-gray-700 dark:text-gray-200">
                            {signalDisclaimer.text ? (
                                <p className="leading-relaxed whitespace-pre-wrap">{signalDisclaimer.text}</p>
                            ) : (
                                <p className="leading-relaxed text-gray-500 dark:text-gray-400">در حال حاضر اعلان فعالی از سمت بک‌اند دریافت نشده است.</p>
                            )}
                            {signalDisclaimer.required && (
                                <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-amber-800 dark:border-amber-600 dark:bg-amber-900/40 dark:text-amber-100">
                                    تا زمانی که این اعلان تایید نشود، اجرای پلن‌های زنده متوقف می‌ماند.
                                </p>
                            )}
                            <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
                                <button
                                    type="button"
                                    onClick={() => handleGuardrailAcknowledge(false)}
                                    disabled={!signalDisclaimer.acknowledged}
                                    className="rounded-md border border-gray-300 px-4 py-2 text-xs font-medium text-gray-600 transition hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-60 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-gray-700"
                                >
                                    لغو تایید
                                </button>
                                <button
                                    type="button"
                                    onClick={() => handleGuardrailAcknowledge(true)}
                                    disabled={signalDisclaimer.acknowledged && !signalDisclaimer.required}
                                    className="rounded-md bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-indigo-300 dark:disabled:bg-indigo-900/40"
                                >
                                    تایید اعلان
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </>
    );
};
