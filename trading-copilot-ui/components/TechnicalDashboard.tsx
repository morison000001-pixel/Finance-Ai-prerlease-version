import React, { useState, useMemo } from 'react';
import { TechnicalDashboardData, TimeSeriesDataPoint } from '../types';
import { ArrowLeftIcon, EyeIcon, EyeOffIcon, ShareIcon } from './icons';
import { buildTechnicalDashboardMock } from '../mocks/dashboardMocks';

// SVG Chart Component
const SvgChart: React.FC<{ data: TimeSeriesDataPoint[], overlays: { data: TimeSeriesDataPoint[], color: string }[], height: number, width: number }> = ({ data, overlays, height, width }) => {
    const allValues = [...data.map(d => d.value), ...overlays.flatMap(o => o.data.map(d => d.value))];
    const maxVal = Math.max(...allValues);
    const minVal = Math.min(...allValues);
    const range = maxVal - minVal === 0 ? 1 : maxVal - minVal;

    const allTimestamps = data.map(d => d.timestamp);
    const maxTime = Math.max(...allTimestamps);
    const minTime = Math.min(...allTimestamps);
    const timeRange = maxTime - minTime === 0 ? 1 : maxTime - minTime;

    const toPath = (points: TimeSeriesDataPoint[]) => points.map((p, i) => {
        const x = ((p.timestamp - minTime) / timeRange) * width;
        const y = height - ((p.value - minVal) / range) * height;
        return `${i === 0 ? 'M' : 'L'} ${x.toFixed(2)} ${y.toFixed(2)}`;
    }).join(' ');

    return (
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-full">
            <path d={toPath(data)} fill="none" stroke="#4f46e5" strokeWidth="2" />
            {overlays.map((overlay, index) => (
                <path key={index} d={toPath(overlay.data)} fill="none" stroke={overlay.color} strokeWidth="1.5" strokeDasharray="4" />
            ))}
        </svg>
    );
};

export const TechnicalDashboard: React.FC<{ onBack: () => void }> = ({ onBack }) => {
    const [timeframe, setTimeframe] = useState<'1H' | '4H' | '1D' | '1W'>('1H');
    const [visibleSignals, setVisibleSignals] = useState<{ [key: string]: boolean }>({ 'TA Sweep': true, Psychology: false, Fusion: true });
    const data = useMemo<TechnicalDashboardData>(() => buildTechnicalDashboardMock(timeframe), [timeframe]);
    
    const toggleSignal = (name: string) => {
        setVisibleSignals(prev => ({...prev, [name]: !prev[name]}));
    };

    const activeOverlays = data.signals
        .filter(s => visibleSignals[s.name])
        .map(s => {
            let color = '#9CA3AF'; // gray
            if (s.type === 'TA') color = '#10B981'; // green
            if (s.type === 'Psychology') color = '#F59E0B'; // amber
            if (s.type === 'Fusion') color = '#EF4444'; // red
            return { data: s.data, color };
        });

    return (
        <div className="flex flex-col h-full bg-gray-100 dark:bg-gray-900">
            <header className="flex-shrink-0 bg-white dark:bg-gray-800 border-b dark:border-gray-700 p-4 flex items-center justify-between">
                <div className="flex items-center space-x-4 rtl:space-x-reverse">
                    <button onClick={onBack} className="p-2 rounded-full hover:bg-gray-200 dark:hover:bg-gray-700">
                        <ArrowLeftIcon className="w-6 h-6 rtl:rotate-180" />
                    </button>
                    <div>
                        <h1 className="text-xl font-bold">{data.assetName}</h1>
                        <p className="text-sm text-gray-500 dark:text-gray-400">Technical and fundamental dashboard</p>
                    </div>
                </div>
                <div className="flex items-center space-x-2 rtl:space-x-reverse">
                    <button className="px-4 py-2 text-sm font-medium border border-gray-300 dark:border-gray-600 rounded-md hover:bg-gray-100 dark:hover:bg-gray-700">Compare asset</button>
                    <button className="p-2 rounded-md border border-gray-300 dark:border-gray-600 hover:bg-gray-100 dark:hover:bg-gray-700">
                        <ShareIcon className="w-5 h-5"/>
                    </button>
                </div>
            </header>

            <div className="p-4 flex items-center space-x-2 rtl:space-x-reverse border-b border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
                {(['1H', '4H', '1D', '1W'] as const).map(tf => (
                    <button key={tf} onClick={() => setTimeframe(tf)} className={`px-3 py-1 text-sm font-semibold rounded-md ${timeframe === tf ? 'bg-indigo-600 text-white' : 'hover:bg-gray-200 dark:hover:bg-gray-700'}`}>
                        {tf}
                    </button>
                ))}
            </div>

            <main className="flex-1 flex overflow-hidden p-4 gap-4">
                <div className="flex-1 flex flex-col bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-4">
                    <h2 className="text-lg font-semibold mb-4">Price chart</h2>
                    <div className="flex-1">
                        <SvgChart data={data.priceData} overlays={activeOverlays} width={800} height={400} />
                    </div>
                </div>

                <aside className="w-64 flex-shrink-0 flex flex-col gap-4">
                    <div className="bg-white dark:bg-gray-800 p-4 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                        <h3 className="font-semibold mb-3">Signal layers</h3>
                        <ul className="space-y-2">
                           {data.signals.map(signal => (
                               <li key={signal.name}>
                                   <button onClick={() => toggleSignal(signal.name)} className="w-full flex items-center justify-between text-sm p-2 rounded-md hover:bg-gray-100 dark:hover:bg-gray-700">
                                       <span>{signal.name}</span>
                                       {visibleSignals[signal.name] ? <EyeIcon className="w-5 h-5 text-indigo-500" /> : <EyeOffIcon className="w-5 h-5 text-gray-400" />}
                                   </button>
                               </li>
                           ))}
                        </ul>
                    </div>
                     <div className="bg-white dark:bg-gray-800 p-4 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 flex-1">
                        <h3 className="font-semibold mb-3">Guardrail events</h3>
                        <ul className="space-y-3 text-sm overflow-y-auto h-full scrollbar-thin">
                            {data.guardrailEvents.map(event => (
                                <li key={event.timestamp}>
                                    <p className="font-medium">{event.description}</p>
                                    <p className="text-xs text-gray-500 dark:text-gray-400">{new Date(event.timestamp).toLocaleString('en-US')}</p>
                                </li>
                            ))}
                        </ul>
                    </div>
                </aside>
            </main>
        </div>
    );
};
