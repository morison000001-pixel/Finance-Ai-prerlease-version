import React from 'react';
import { PlanSummaryData } from '../../types';
import { Card } from './Card';

interface PlanSummaryCardProps {
    data: PlanSummaryData;
}

export const PlanSummaryCard: React.FC<PlanSummaryCardProps> = ({ data }) => (
    <Card title="Plan Summary & Results">
        <p><strong>Symbol:</strong> {data.symbol}</p>
        <p><strong>Timeframe:</strong> {data.timeframe}</p>
        <p><strong>Strategy:</strong> {data.strategy}</p>
        <p><strong>Outputs:</strong> {data.outputs.join(', ')}</p>
    </Card>
);
