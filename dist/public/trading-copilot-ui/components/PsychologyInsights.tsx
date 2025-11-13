import React, { useMemo } from 'react';
import { TimeSeriesDataPoint } from '../types';
import { ArrowLeftIcon } from './icons';
import { buildPsychologyInsightsMock } from '../mocks/dashboardMocks';

const ScoreChart: React.FC<{ data: TimeSeriesDataPoint[], height: number, width: number }> = ({ data, height, width }) => {
    const maxVal = 100;
    const minVal = 0;

    const allTimestamps = data.map(d => d.timestamp);
    const maxTime = Math.max(...allTimestamps);
    const minTime = Math.min(...allTimestamps);
    const timeRange = maxTime - minTime === 0 ? 1 : maxTime - minTime;

    const toPath = (points: TimeSeriesDataPoint[]) => points.map((p, i) => {
        const x = ((p.timestamp - minTime) / timeRange) * width;
        const y = height - ((p.value - minVal) / (maxVal - minVal)) * height;
        return `${i === 0 ? 'M' : 'L'} ${x.toFixed(2)} ${y.toFixed(2)}`;
    }).join(' ');

    const path = toPath(data);

    const gradientId = "scoreGradient";

    return (
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-full">
            <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#4f46e5" stopOpacity="0.4" />
                    <stop offset="100%" stopColor="#4f46e5" stopOpacity="0" />
                </linearGradient>
            </defs>
            <path d={path} fill="none" stroke="#4f46e5" strokeWidth="2" />
            <path d={`${path} L ${width} ${height} L 0 ${height} Z`} fill={`url(#${gradientId})`} />
        </svg>
    );
};

export const PsychologyInsights: React.FC<{ onBack: () => void }> = ({ onBack }) => {
    const data = useMemo(() => buildPsychologyInsightsMock(), []);

    return (
        <div className="flex flex-col h-full bg-gray-100 dark:bg-gray-900">
            <header className="flex-shrink-0 bg-white dark:bg-gray-800 border-b dark:border-gray-700 p-4 flex items-center">
                <button onClick={onBack} className="p-2 rounded-full hover:bg-gray-200 dark:hover:bg-gray-700 ml-4 rtl:mr-4 rtl:ml-0">
                    <ArrowLeftIcon className="w-6 h-6 rtl:rotate-180" />
                </button>
                <div>
                    <h1 className="text-xl font-bold">Psychology intelligence</h1>
                    <p className="text-sm text-gray-500 dark:text-gray-400">Score trend and decision log</p>
                </div>
            </header>

            <main className="flex-1 overflow-y-auto p-6 space-y-6">
                <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6">
                    <div className="flex justify-between items-start">
                        <div>
                             <h2 className="text-lg font-semibold">Psychology score trend</h2>
                             <p className="text-sm text-gray-500 dark:text-gray-400">Last 30 days</p>
                        </div>
                        <div className="text-right rtl:text-left">
                            <p className="text-sm text-gray-500 dark:text-gray-400">Current score</p>
                            <p className="text-3xl font-bold text-indigo-600 dark:text-indigo-400">{data.scoreHistory[data.scoreHistory.length - 1].value}</p>
                        </div>
                    </div>
                    <div className="mt-4 h-64">
                         <ScoreChart data={data.scoreHistory} width={800} height={250} />
                    </div>
                </div>

                <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                    <h2 className="text-lg font-semibold p-6 border-b border-gray-200 dark:border-gray-700">Decision log</h2>
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm text-left rtl:text-right text-gray-500 dark:text-gray-400">
                            <thead className="text-xs text-gray-700 uppercase bg-gray-50 dark:bg-gray-700 dark:text-gray-400">
                                <tr>
                                    <th scope="col" className="px-6 py-3">Date</th>
                                    <th scope="col" className="px-6 py-3">Decision</th>
                                    <th scope="col" className="px-6 py-3 text-center">Score change</th>
                                </tr>
                            </thead>
                            <tbody>
                                {data.decisionLog.map((log, index) => (
                                    <tr key={index} className="bg-white border-b dark:bg-gray-800 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-600">
                                        <td className="px-6 py-4">{new Date(log.timestamp).toLocaleDateString('en-US')}</td>
                                        <td className="px-6 py-4 font-medium text-gray-900 dark:text-white">{log.decision}</td>
                                        <td className={`px-6 py-4 text-center font-semibold ${log.scoreChange >= 0 ? 'text-green-500' : 'text-red-500'}`}>
                                            {log.scoreChange >= 0 ? `+${log.scoreChange}` : log.scoreChange}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            </main>
        </div>
    );
};
