import { useCallback, type FC, type KeyboardEvent } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { EditIcon, SearchIcon, UserIcon, PinIcon, TrashIcon, EmptyBoxIcon, ChartBarIcon, AlertTriangleIcon, CompassIcon } from './components/icons';
import { ChatProvider, useChatContext } from './contexts/ChatContext';
import { Conversation } from './types';
import { AppRoutes } from './AppRoutes';

const AppContent: FC = () => {
    const {
        setConversations,
        activeConversationId,
        setActiveConversationId,
        filterQuery,
        setFilterQuery,
        filteredConversations,
        clearGuardrailState,
    } = useChatContext();
    const navigate = useNavigate();
    const location = useLocation();
    const isChatRoute = location.pathname.startsWith('/chat');

    const handleNewChat = useCallback(() => {
        const timestamp = Date.now();
        const newConversation: Conversation = {
            id: `${timestamp}`,
            title: 'مکالمه جدید',
            messages: [],
            timestamp,
            isPinned: false,
        };
        setConversations((previous: Conversation[]) => [newConversation, ...previous]);
        setActiveConversationId(newConversation.id);
        navigate('/chat');
    }, [navigate, setActiveConversationId, setConversations]);

    const handleSelectConversation = useCallback((id: string) => {
        setActiveConversationId(id);
        navigate('/chat');
    }, [navigate, setActiveConversationId]);

    const handleSelectConversationKeyDown = useCallback((event: KeyboardEvent<HTMLDivElement>, id: string) => {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            handleSelectConversation(id);
        }
    }, [handleSelectConversation]);

    const handleDeleteConversation = useCallback((id: string) => {
        setConversations((previous: Conversation[]) => {
            const updated = previous.filter((conversation) => conversation.id !== id);
            if (activeConversationId === id) {
                setActiveConversationId(updated[0]?.id ?? null);
            }
            return updated;
        });
        clearGuardrailState(id);
    }, [activeConversationId, clearGuardrailState, setActiveConversationId, setConversations]);

    const handleTogglePin = useCallback((id: string) => {
        setConversations((previous: Conversation[]) =>
            previous.map((conversation: Conversation) =>
                conversation.id === id
                    ? { ...conversation, isPinned: !conversation.isPinned }
                    : conversation
            )
        );
    }, [setConversations]);

    const handleDemoMock = useCallback(() => {
        /* placeholder for demo trigger */
    }, []);

    return (
        <div className="flex h-screen bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100">
            <div className="hidden md:flex flex-col w-72 bg-gray-50 dark:bg-gray-900 border-l border-gray-200 dark:border-gray-700 rtl:border-r rtl:border-l-0">
                <div className="p-3 flex items-center justify-between border-b border-gray-200 dark:border-gray-700">
                    <h2 className="font-semibold text-lg">تاریخچه</h2>
                    <button
                        onClick={handleNewChat}
                        title="چت جدید"
                        aria-label="چت جدید"
                        data-testid="new-chat-button"
                        className="p-2 rounded-md hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
                    >
                        <EditIcon className="w-5 h-5" />
                    </button>
                </div>
                <div className="p-3 border-b border-gray-200 dark:border-gray-700">
                    <div className="relative">
                        <input
                            type="text"
                            placeholder="جستجوی مکالمات..."
                            value={filterQuery}
                            onChange={(event) => setFilterQuery(event.target.value)}
                            className="w-full bg-gray-200 dark:bg-gray-800 border-transparent rounded-md py-2 pr-10 rtl:pl-10 rtl:pr-4 text-sm focus:ring-indigo-500 focus:border-indigo-500"
                        />
                        <SearchIcon className="absolute right-3 rtl:left-3 rtl:right-auto top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                    </div>
                </div>
                <div className="flex-1 overflow-y-auto scrollbar-thin p-2">
                    {filteredConversations.length > 0 ? (
                        <ul className="space-y-1">
                            {filteredConversations.map((conversation) => (
                                <li key={conversation.id}>
                                    <div
                                        role="button"
                                        tabIndex={0}
                                        onClick={() => handleSelectConversation(conversation.id)}
                                        onKeyDown={(event) => handleSelectConversationKeyDown(event, conversation.id)}
                                        className={`w-full text-right rtl:text-left p-2 rounded-md flex items-center justify-between group ${activeConversationId === conversation.id && isChatRoute ? 'bg-indigo-100 dark:bg-indigo-900/50' : 'hover:bg-gray-200 dark:hover:bg-gray-700/50'}`}
                                    >
                                        <span className="truncate text-sm font-medium">{conversation.title}</span>
                                        <div className="flex items-center opacity-0 group-hover:opacity-100 transition-opacity">
                                            <button
                                                onClick={(event) => {
                                                    event.stopPropagation();
                                                    handleTogglePin(conversation.id);
                                                }}
                                                className={`p-1 rounded hover:bg-gray-300 dark:hover:bg-gray-600 ${conversation.isPinned ? 'text-indigo-500' : 'text-gray-400'}`}
                                            >
                                                <PinIcon className="w-4 h-4" />
                                            </button>
                                            <button
                                                onClick={(event) => {
                                                    event.stopPropagation();
                                                    handleDeleteConversation(conversation.id);
                                                }}
                                                className="p-1 rounded text-gray-400 hover:bg-red-200 dark:hover:bg-red-800/50 hover:text-red-600 dark:hover:text-red-400"
                                            >
                                                <TrashIcon className="w-4 h-4" />
                                            </button>
                                        </div>
                                    </div>
                                </li>
                            ))}
                        </ul>
                    ) : (
                        <div className="text-center py-10 text-gray-500">
                            <EmptyBoxIcon className="w-16 h-16 mx-auto" />
                            <p className="mt-2 text-sm">تاریخچه‌ای یافت نشد.</p>
                        </div>
                    )}
                </div>
                <div className="p-2 border-t border-gray-200 dark:border-gray-700">
                    <h3 className="px-2 pt-2 text-xs font-semibold text-gray-500 uppercase tracking-wider">داشبوردها</h3>
                    <ul className="mt-2 space-y-1">
                        <li>
                            <NavLink
                                to="/technical-dashboard"
                                className={({ isActive }) =>
                                    `w-full flex items-center space-x-2 rtl:space-x-reverse p-2 rounded-md text-sm font-medium ${isActive ? 'bg-indigo-100 dark:bg-indigo-900/50 text-indigo-700 dark:text-indigo-200' : 'hover:bg-gray-200 dark:hover:bg-gray-700/50'}`
                                }
                            >
                                <ChartBarIcon className="w-5 h-5" />
                                <span>داشبورد تکنیکال</span>
                            </NavLink>
                        </li>
                        <li>
                            <NavLink
                                to="/indicator-explorer"
                                className={({ isActive }) =>
                                    `w-full flex items-center space-x-2 rtl:space-x-reverse p-2 rounded-md text-sm font-medium ${isActive ? 'bg-indigo-100 dark:bg-indigo-900/50 text-indigo-700 dark:text-indigo-200' : 'hover:bg-gray-200 dark:hover:bg-gray-700/50'}`
                                }
                            >
                                <CompassIcon className="w-5 h-5" />
                                <span>اکسپلور سیگنال</span>
                            </NavLink>
                        </li>
                        <li>
                            <NavLink
                                to="/psychology-insights"
                                className={({ isActive }) =>
                                    `w-full flex items-center space-x-2 rtl:space-x-reverse p-2 rounded-md text-sm font-medium ${isActive ? 'bg-indigo-100 dark:bg-indigo-900/50 text-indigo-700 dark:text-indigo-200' : 'hover:bg-gray-200 dark:hover:bg-gray-700/50'}`
                                }
                            >
                                <AlertTriangleIcon className="w-5 h-5" />
                                <span>هوش روانشناسی</span>
                            </NavLink>
                        </li>
                    </ul>
                </div>
                <div className="p-4 border-t border-gray-200 dark:border-gray-700">
                    <div className="flex items-center space-x-3 rtl:space-x-reverse">
                        <div className="w-10 h-10 rounded-full bg-indigo-500 flex items-center justify-center text-white font-bold">
                            <UserIcon className="w-6 h-6" />
                        </div>
                        <div>
                            <p className="font-semibold">کاربر</p>
                            <p className="text-xs text-gray-500 dark:text-gray-400">تنظیمات سریع</p>
                        </div>
                    </div>
                    <div className="mt-4 space-y-2 text-sm text-gray-600 dark:text-gray-300">
                        <p>پرسونای کوچ: <strong>تحلیلگر</strong></p>
                        <p>Follow-up: <strong>فعال</strong></p>
                        <p>زبان/تون: <strong>فارسی/رسمی</strong></p>
                    </div>
                    <button
                        onClick={handleDemoMock}
                        className="w-full mt-4 bg-indigo-600 text-white py-2 rounded-md hover:bg-indigo-700 transition-colors text-sm"
                    >
                        اجرای Demo Mock
                    </button>
                </div>
            </div>
            <div className="flex-1 flex flex-col bg-white dark:bg-gray-800">
                <AppRoutes onNavigateBackToChat={() => navigate('/chat')} />
            </div>
        </div>
    );
};

const App: FC = () => (
    <ChatProvider>
        <AppContent />
    </ChatProvider>
);

export default App;