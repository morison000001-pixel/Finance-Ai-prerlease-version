import React from 'react';
import { PlanSummaryData } from '../../types';
import { Card } from './Card';

interface PlanSummaryCardProps {
    data: PlanSummaryData;
}

export const PlanSummaryCard: React.FC<PlanSummaryCardProps> = ({ data }) => (
    <Card title="خلاصه پلن/نتایج">
        <p><strong>نماد:</strong> {data.symbol}</p>
        <p><strong>تایم‌فریم:</strong> {data.timeframe}</p>
        <p><strong>استراتژی:</strong> {data.strategy}</p>
        <p><strong>خروجی‌ها:</strong> {data.outputs.join(', ')}</p>
    </Card>
);
