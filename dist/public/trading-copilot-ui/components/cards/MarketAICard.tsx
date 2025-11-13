import React from 'react';
import { MarketAIData } from '../../types';
import { Card } from './Card';

interface MarketAICardProps {
    data: MarketAIData;
}

export const MarketAICard: React.FC<MarketAICardProps> = ({ data }) => (
    <Card title="Market Intelligence">
        <p><strong>Market Pulse:</strong> {data.marketPulse}</p>
        <p><strong>TA sweep:</strong> {data.taSweep}</p>
        <p><strong>Forecast:</strong> {data.forecast}</p>
        <p><strong>Notes:</strong> {data.notes}</p>
    </Card>
);
