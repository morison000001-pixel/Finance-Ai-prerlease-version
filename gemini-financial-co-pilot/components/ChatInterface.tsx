import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Message, Sender, PlanStatus, BotResponseData, Conversation, ChatComplianceInfo } from '../types';
import { PlusIcon, SendIcon, MicIcon, PaperclipIcon, CompassIcon, UserIcon } from './icons';
import { DownloadCard, FusionSignalCard, GuardrailCard, MarketAICard, MetricsCard, PlanSummaryCard, PsychologyAICard } from './cards';
import { Switch } from './common/Switch';
import { PlanStatusDisplay } from './common/PlanStatusDisplay';
import { useChatContext } from '../contexts/ChatContext';
import { cloneBotResponse } from '../mocks/chatMocks';
import { guardrailApi } from '../services/guardrailService';
import type { ChatCompletion } from '../services/chatProvider';
export const ChatInterface: React.FC = () => {
    const {
        activeConversation,
        activeConversationId,
        setConversations,
        chatProvider,
        providerMode,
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
    const [signalDisclaimer, setSignalDisclaimer] = useState<{ text?: string; required: boolean; acknowledged: boolean }>(
        {
            text: undefined,
            required: false,
            acknowledged: false,
        },
    );
    const previousPlanStatusRef = useRef<PlanStatus>(PlanStatus.Idle);

    const chatEndRef = useRef<HTMLDivElement>(null);
    
    const scrollToBottom = () => { chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }); };
    useEffect(() => { scrollToBottom(); }, [activeConversation?.messages]);
    useEffect(() => {
        previousPlanStatusRef.current = currentPlanStatus;
    }, [currentPlanStatus]);

    useEffect(() => {
        setSignalDisclaimer({ text: undefined, required: false, acknowledged: false });
    }, [activeConversationId]);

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
            })
            .catch((error) => {
                console.warn('Failed to fetch guardrail status; continuing with local state.', error);
                if (!isCancelled) {
                    setGuardrailAcknowledged(false);
                    setCooldownActive(false);
                    setOverrideRequested(false);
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
                return;
            }

            const previousValue = guardrailAcknowledged;
            setGuardrailAcknowledged(value);

            guardrailApi
                .acknowledge({
                    conversationId: activeConversationId,
                    acknowledged: value,
                    timestamp: Date.now(),
                })
                .then(() => {
                    if (!value) {
                        setOverrideRequested(false);
                    }
                })
                .catch((error) => {
                    console.error('Failed to update guardrail acknowledgement', error);
                    setGuardrailAcknowledged(previousValue);
                });
        },
        [activeConversationId, guardrailAcknowledged],
    );

    const handleGuardrailOverride = useCallback(() => {
        if (!guardrailAcknowledged || isDryRun || !activeConversationId) {
            return;
        }

        const previousStatus = previousPlanStatusRef.current;
        setOverrideRequested(true);
        setCurrentPlanStatus(PlanStatus.InProgress);
        setCooldownActive(false);

        guardrailApi
            .requestOverride({ conversationId: activeConversationId })
            .catch((error) => {
                console.error('Failed to request guardrail override', error);
                setOverrideRequested(false);
                setCurrentPlanStatus(previousStatus);
            });
    }, [activeConversationId, guardrailAcknowledged, isDryRun]);

    const handleAcceptSignalDisclaimer = useCallback(() => {
        setSignalDisclaimer((previous) => ({
            text: previous.text,
            required: previous.required,
            acknowledged: true,
        }));
    }, []);
    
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
                setGuardrailAcknowledged(false);
                setOverrideRequested(false);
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
                            {activeConversation.messages.map(msg => (
                                <div key={msg.id} className={`flex items-start gap-4 ${msg.sender === Sender.User ? 'justify-end' : 'justify-start'}`}>
                                    {msg.sender === Sender.Bot && <div className="w-8 h-8 rounded-full bg-indigo-500 flex-shrink-0" />}
                                    <div className={`max-w-2xl w-full space-y-3 ${msg.sender === Sender.User ? 'text-right' : 'text-left'}`}>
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
        </>
    );
};
