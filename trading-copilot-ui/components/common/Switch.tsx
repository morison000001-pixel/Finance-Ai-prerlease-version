import React, { useId } from 'react';

interface SwitchProps {
    label: string;
    enabled: boolean;
    onChange: (enabled: boolean) => void;
}

export const Switch: React.FC<SwitchProps> = ({ label, enabled, onChange }) => {
    const switchId = useId();

    return (
        <label
            htmlFor={switchId}
            className="flex items-center space-x-2 rtl:space-x-reverse cursor-pointer text-sm text-gray-600 dark:text-gray-300"
        >
            <span className="select-none">{label}</span>
            <span
                className={`${enabled ? 'bg-indigo-600' : 'bg-gray-300 dark:bg-gray-600'} relative inline-flex h-6 w-11 items-center rounded-full transition-colors`}
                aria-hidden="true"
            >
                <span
                    className={`${enabled ? 'translate-x-6 rtl:-translate-x-6' : 'translate-x-1 rtl:-translate-x-1'} inline-block h-4 w-4 transform rounded-full bg-white transition-transform`}
                />
            </span>
            <input
                id={switchId}
                type="checkbox"
                className="sr-only"
                checked={enabled}
                onChange={(event) => onChange(event.target.checked)}
                role="switch"
                aria-checked={enabled}
                aria-label={label}
            />
        </label>
    );
};
