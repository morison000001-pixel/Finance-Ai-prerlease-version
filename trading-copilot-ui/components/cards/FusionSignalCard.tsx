import React from 'react';
import { FusionSignalData } from '../../types';
import { Card } from './Card';

interface FusionSignalCardProps {
    data: FusionSignalData;
}

export const FusionSignalCard: React.FC<FusionSignalCardProps> = ({ data }) => (
    <Card title="Fusion Signal Summary" className="bg-indigo-50 dark:bg-indigo-900/50 border-indigo-200 dark:border-indigo-800">
        <div className="text-center">
            <p className="text-sm text-indigo-700 dark:text-indigo-200">Composite Score</p>
            <p className="text-4xl font-bold text-indigo-800 dark:text-indigo-100 my-2">{data.score}</p>
            <div className="flex justify-center items-center space-x-4 rtl:space-x-reverse">
                <span className="text-indigo-700 dark:text-indigo-300">Posture: {data.posture}</span>
                <span className="text-indigo-700 dark:text-indigo-300">Confidence: {data.confidence}%</span>
            </div>
        </div>
    </Card>
);
