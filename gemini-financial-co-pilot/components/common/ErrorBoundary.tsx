import { Component, type ErrorInfo, type ReactNode } from 'react';

interface ErrorBoundaryProps {
    fallback?: ReactNode;
    children?: ReactNode;
}

interface ErrorBoundaryState {
    hasError: boolean;
}

/**
 * Lightweight boundary to keep lazy-loaded surfaces from crashing the shell.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
    public state: ErrorBoundaryState = { hasError: false };

    static getDerivedStateFromError(): ErrorBoundaryState {
        return { hasError: true };
    }

    componentDidCatch(error: Error, info: ErrorInfo) {
        console.error('Dashboard boundary caught an error', error, info);
    }

    render(): ReactNode {
        if (this.state.hasError) {
            return this.props.fallback ?? (
                <div role="alert" className="flex h-full items-center justify-center p-6 text-center">
                    <div className="space-y-2 text-sm text-gray-700 dark:text-gray-200">
                        <p>بارگذاری این بخش با خطا مواجه شد.</p>
                        <p className="text-xs text-gray-500 dark:text-gray-400">Something went wrong while loading this view.</p>
                    </div>
                </div>
            );
        }

        return this.props.children;
    }
}
