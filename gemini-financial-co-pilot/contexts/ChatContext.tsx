import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { Conversation, ChatProviderMode } from '../types';
import { getInitialConversations } from '../mocks/chatMocks';
import { createBackendChatProvider, createGeminiChatProvider, createMockChatProvider, ChatCompletionProvider } from '../services/chatProvider';
import { getGeminiResponse } from '../services/geminiService';
import { apiClient } from '../services/apiClient';
import { createChatApi } from '../services/api/chatApi';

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
    const providers = useMemo<ChatCompletionProvider[]>(
        () => [
            createMockChatProvider(),
            createGeminiChatProvider(getGeminiResponse),
            createBackendChatProvider(chatApi),
        ],
        [chatApi],
    );
    const [providerMode, setProviderMode] = useState<ChatProviderMode>('mock');
    const chatProvider = useMemo(
        () => providers.find((provider: ChatCompletionProvider) => provider.id === providerMode) ?? providers[0],
        [providerMode, providers],
    );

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
