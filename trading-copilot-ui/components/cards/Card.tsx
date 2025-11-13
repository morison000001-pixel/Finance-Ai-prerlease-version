import React, { useId } from 'react';

interface CardProps {
    title: string;
    children: React.ReactNode;
    icon?: React.ReactNode;
    className?: string;
    headingId?: string;
    role?: string;
}

export const Card: React.FC<CardProps> = ({ title, children, icon, className = '', headingId, role = 'region' }) => {
    const generatedHeadingId = useId();
    const titleId = headingId ?? generatedHeadingId;

    return (
        <section
            role={role}
            aria-labelledby={titleId}
            className={`bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4 shadow-sm ${className}`}
        >
            <div className="flex items-center mb-3 text-gray-800 dark:text-gray-100">
                {icon && <span className="mr-2 rtl:ml-2">{icon}</span>}
                <h3 id={titleId} className="font-semibold text-base">
                    {title}
                </h3>
            </div>
            <div className="text-gray-600 dark:text-gray-300 text-sm space-y-2">
                {children}
            </div>
        </section>
    );
};
