import { Suspense, lazy, type FC } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { ChatInterface } from './components/ChatInterface';
import { ErrorBoundary } from './components/common/ErrorBoundary';

interface AppRoutesProps {
    onNavigateBackToChat: () => void;
}

const TechnicalDashboard = lazy(async () => {
    const module = await import('./components/TechnicalDashboard');
    return { default: module.TechnicalDashboard };
});

const PsychologyInsights = lazy(async () => {
    const module = await import('./components/PsychologyInsights');
    return { default: module.PsychologyInsights };
});

const IndicatorExplorer = lazy(async () => {
    const module = await import('./components/IndicatorExplorer');
    return { default: module.IndicatorExplorer };
});

const dashboardLoadingFallback = (
    <div className="flex h-full items-center justify-center p-6 text-center">
        <div className="space-y-2 text-sm text-gray-700 dark:text-gray-200">
            <p>در حال بارگذاری داشبورد...</p>
            <p className="text-xs text-gray-500 dark:text-gray-400">Loading dashboard view…</p>
        </div>
    </div>
);

const dashboardErrorFallback = (
    <div className="flex h-full items-center justify-center p-6 text-center">
        <div className="space-y-2 text-sm text-red-700 dark:text-red-200">
            <p>بارگذاری داشبورد ممکن نشد.</p>
            <p className="text-xs text-red-500 dark:text-red-300">Unable to load dashboard content.</p>
        </div>
    </div>
);

export const AppRoutes: FC<AppRoutesProps> = ({ onNavigateBackToChat }) => (
    <Routes>
        <Route path="/chat" element={<ChatInterface />} />
        <Route
            path="/technical-dashboard"
            element={(
                <ErrorBoundary fallback={dashboardErrorFallback}>
                    <Suspense fallback={dashboardLoadingFallback}>
                        <TechnicalDashboard onBack={onNavigateBackToChat} />
                    </Suspense>
                </ErrorBoundary>
            )}
        />
        <Route
            path="/psychology-insights"
            element={(
                <ErrorBoundary fallback={dashboardErrorFallback}>
                    <Suspense fallback={dashboardLoadingFallback}>
                        <PsychologyInsights onBack={onNavigateBackToChat} />
                    </Suspense>
                </ErrorBoundary>
            )}
        />
        <Route
            path="/indicator-explorer"
            element={(
                <ErrorBoundary fallback={dashboardErrorFallback}>
                    <Suspense fallback={dashboardLoadingFallback}>
                        <IndicatorExplorer onBack={onNavigateBackToChat} />
                    </Suspense>
                </ErrorBoundary>
            )}
        />
        <Route path="/" element={<Navigate to="/chat" replace />} />
        <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
);
