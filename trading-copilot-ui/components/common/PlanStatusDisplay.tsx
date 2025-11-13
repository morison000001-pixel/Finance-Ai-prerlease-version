import React from 'react';
import { PlanStatus } from '../../types';

const STATUS_STYLES: Record<PlanStatus, string> = {
    [PlanStatus.InProgress]: 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200',
    [PlanStatus.Success]: 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200',
    [PlanStatus.Error]: 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200',
    [PlanStatus.Warning]: 'bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200',
    [PlanStatus.Cooldown]: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200',
    [PlanStatus.Idle]: 'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200',
};

interface PlanStatusDisplayProps {
    status: PlanStatus;
}

export const PlanStatusDisplay: React.FC<PlanStatusDisplayProps> = ({ status }) => {
    if (status === PlanStatus.Idle) {
        return null;
    }

    return (
        <span className={`text-xs font-medium px-2.5 py-1 rounded-full inline-block ${STATUS_STYLES[status]}`}>
            Status: {status}
        </span>
    );
};
