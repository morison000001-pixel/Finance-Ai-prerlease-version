import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Conversation, ChatProviderMode } from '../types';
import { getInitialConversations } from '../mocks/chatMocks';
import {
    createBackendChatProvider,
    createHostedChatProvider,
    createMockChatProvider,
    ChatCompletionProvider,
} from '../services/chatProvider';
import { getHostedLLMResponse } from '../services/hostedLLMService';
import { apiClient } from '../services/apiClient';
import { createChatApi } from '../services/api/chatApi';
import {
    type GuardrailStateMap,
    type StoredGuardrailState,
    mergeGuardrailState,
    readGuardrailStateMap,
    writeGuardrailStateMap,
} from './guardrailStorage';

interface ChatContextValue {
    conversations: Conversation[];
    setConversations: React.Dispatch<React.SetStateAction<Conversation[]>>;
    activeConversationId: string | null;
    setActiveConversationId: React.Dispatch<React.SetStateAction<string | null>>;
    activeConversation: Conversation | undefined;
    filterQuery: string;
    setFilterQuery: React.Dispatch<React.SetStateAction<string>>;
    filteredConversations: Conversation[];
    providerMode: ChatProviderMode;
    setProviderMode: React.Dispatch<React.SetStateAction<ChatProviderMode>>;
    chatProvider: ChatCompletionProvider;
    providers: ChatCompletionProvider[];
    backendBaseUrl?: string;
    isBackendMocked: boolean;
    guardrailState: GuardrailStateMap;
    updateGuardrailState: (conversationId: string, updates: Partial<StoredGuardrailState>) => void;
    clearGuardrailState: (conversationId: string) => void;
}

export const ChatContext = createContext<ChatContextValue | undefined>(undefined);

interface ChatProviderProps {
    children: ReactNode;
}

export const ChatProvider = ({ children }: ChatProviderProps) => {
    const initialConversations = useMemo(() => getInitialConversations(), []);
    const [conversations, setConversations] = useState<Conversation[]>(initialConversations);
    const [activeConversationId, setActiveConversationId] = useState<string | null>(initialConversations[0]?.id ?? null);
    const [filterQuery, setFilterQuery] = useState('');
    const backendBaseUrl = apiClient.baseUrl;
    const isBackendMocked = apiClient.isMocking;
    const chatApi = useMemo(() => createChatApi(apiClient), []);
    const [guardrailState, setGuardrailState] = useState<GuardrailStateMap>(() => readGuardrailStateMap());
    const providers = useMemo<ChatCompletionProvider[]>(
        () => [
            createMockChatProvider(),
            createHostedChatProvider(getHostedLLMResponse),
            createBackendChatProvider(chatApi),
        ],
        [chatApi],
    );
    const [providerMode, setProviderMode] = useState<ChatProviderMode>('mock');
    const chatProvider = useMemo(
        () => providers.find((provider: ChatCompletionProvider) => provider.id === providerMode) ?? providers[0],
        [providerMode, providers],
    );

    useEffect(() => {
        writeGuardrailStateMap(guardrailState);
    }, [guardrailState]);

    const updateGuardrailState = useCallback(
        (conversationId: string, updates: Partial<StoredGuardrailState>) => {
            if (!conversationId) {
                return;
            }
            setGuardrailState((previous: GuardrailStateMap) => ({
                ...previous,
                [conversationId]: mergeGuardrailState(previous[conversationId], updates),
            }));
        },
        [],
    );

    const clearGuardrailState = useCallback((conversationId: string) => {
        if (!conversationId) {
            return;
        }
        setGuardrailState((previous: GuardrailStateMap) => {
            if (!previous[conversationId]) {
                return previous;
            }
            const next = { ...previous };
            delete next[conversationId];
            return next;
        });
    }, []);

    const filteredConversations = useMemo(() => {
        return conversations
            .filter((conversation: Conversation) =>
                conversation.title.toLowerCase().includes(filterQuery.toLowerCase()),
            )
            .sort((a: Conversation, b: Conversation) => {
                if (a.isPinned && !b.isPinned) return -1;
                if (!a.isPinned && b.isPinned) return 1;
                return b.timestamp - a.timestamp;
            });
    }, [conversations, filterQuery]);

    const activeConversation = useMemo(
        () => conversations.find((conversation: Conversation) => conversation.id === activeConversationId),
        [conversations, activeConversationId]
    );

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
            providers,
            backendBaseUrl,
            isBackendMocked,
            guardrailState,
            updateGuardrailState,
            clearGuardrailState,
        }),
        [
            conversations,
            activeConversation,
            activeConversationId,
            filterQuery,
            filteredConversations,
            providerMode,
            setProviderMode,
            chatProvider,
            providers,
            backendBaseUrl,
            isBackendMocked,
            guardrailState,
            updateGuardrailState,
            clearGuardrailState,
        ]
    );

    return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
};

export const useChatContext = (): ChatContextValue => {
    const context = useContext(ChatContext);
    if (!context) {
        throw new Error('useChatContext must be used within a ChatProvider');
    }
    return context;
};
