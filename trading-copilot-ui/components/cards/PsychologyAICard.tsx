import React from 'react';
import { PsychologyAIData } from '../../types';
import { Card } from './Card';

interface PsychologyAICardProps {
    data: PsychologyAIData;
}

export const PsychologyAICard: React.FC<PsychologyAICardProps> = ({ data }) => (
    <Card title="Psychology Coach">
        <div className="flex items-center justify-between">
            <span>Score: {data.score}/100</span>
            <span className="text-xs font-medium px-2 py-1 rounded-full bg-indigo-100 text-indigo-800 dark:bg-indigo-900 dark:text-indigo-200">{data.level}</span>
        </div>
        <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2.5 my-2">
            <div className="bg-indigo-600 h-2.5 rounded-full" style={{ width: `${data.score}%` }} />
        </div>
        <p><strong>Active biases:</strong> {data.biases.join(', ')}</p>
    <p><strong>Recommendations:</strong> {data.recommendations.join(', ')}</p>
        <p><strong>Cooldown:</strong> {data.cooldown}</p>
    </Card>
);
