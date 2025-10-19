import { type FC } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { ChatInterface } from './components/ChatInterface';
import { PsychologyInsights } from './components/PsychologyInsights';
import { TechnicalDashboard } from './components/TechnicalDashboard';

interface AppRoutesProps {
    onNavigateBackToChat: () => void;
}

export const AppRoutes: FC<AppRoutesProps> = ({ onNavigateBackToChat }) => (
    <Routes>
    <Route path="/chat" element={<ChatInterface />} />
        <Route path="/technical-dashboard" element={<TechnicalDashboard onBack={onNavigateBackToChat} />} />
        <Route path="/psychology-insights" element={<PsychologyInsights onBack={onNavigateBackToChat} />} />
        <Route path="/" element={<Navigate to="/chat" replace />} />
        <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
);
