import React, { useMemo } from 'react';
import { MetricsData } from '../../types';
import { Card } from './Card';

interface MetricsCardProps {
    data: MetricsData;
}

export const MetricsCard: React.FC<MetricsCardProps> = ({ data }) => {
    const pathDefinition = useMemo(() => {
        const points = data.trend;
        const width = 120;
        const height = 40;
        const max = Math.max(...points, 0);
        const min = Math.min(...points, 0);
        const range = max - min === 0 ? 1 : max - min;
        return points
            .map((point, index) => {
                const x = (index / (points.length - 1)) * width;
                const y = height - ((point - min) / range) * height;
                return `${index === 0 ? 'M' : 'L'} ${x.toFixed(2)} ${y.toFixed(2)}`;
            })
            .join(' ');
    }, [data.trend]);

    return (
        <Card title={data.title}>
            <div className="flex items-center justify-between">
                <span className="text-2xl font-bold text-gray-800 dark:text-gray-100">{data.value}</span>
                <svg viewBox="0 0 120 40" className="w-24 h-10 rtl:transform rtl:scale-x-[-1]">
                    <path d={pathDefinition} fill="none" stroke="#4f46e5" strokeWidth="2" />
                </svg>
            </div>
        </Card>
    );
};
