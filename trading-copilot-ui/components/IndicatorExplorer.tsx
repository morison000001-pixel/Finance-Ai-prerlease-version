import React, { useEffect, useMemo, useState } from 'react';
import { fetchIndicatorExplorerSnapshot } from '../services/api/indicatorApi';
import type { IndicatorAvailability, IndicatorDefinition, IndicatorExplorerSnapshot, StrategyDefinition } from '../types';
import { ArrowLeftIcon, CompassIcon, SearchIcon, ChartBarIcon } from './icons';

interface IndicatorExplorerProps {
    onBack: () => void;
}

const availabilityLabels: Record<IndicatorAvailability, string> = {
    stable: 'Stable',
    beta: 'Beta',
    experimental: 'Experimental',
};

const availabilityStyles: Record<IndicatorAvailability, string> = {
    stable: 'bg-emerald-100 text-emerald-700 border border-emerald-200',
    beta: 'bg-indigo-100 text-indigo-700 border border-indigo-200',
    experimental: 'bg-amber-100 text-amber-700 border border-amber-200',
};

const formatPercent = new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: 1 });
const formatNumber = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const formatDateTime = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short' });

const matchesSearch = (indicator: IndicatorDefinition, query: string) => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) {
        return true;
    }
    const haystack = [
        indicator.name,
        indicator.description,
        indicator.category,
        indicator.tags.join(' '),
        indicator.signalTypes.join(' '),
    ].join(' ').toLowerCase();
    return haystack.includes(normalized);
};

const LoadingSkeleton: React.FC = () => (
    <div className="space-y-4">
        {[0, 1, 2].map((row) => (
            <div key={row} className="animate-pulse space-y-2">
                <div className="h-4 bg-gray-200 dark:bg-gray-700 rounded w-1/3" />
                <div className="h-24 bg-gray-100 dark:bg-gray-800 rounded" />
            </div>
        ))}
    </div>
);

const AvailabilityBadge: React.FC<{ availability: IndicatorAvailability }> = ({ availability }) => (
    <span className={`inline-flex items-center px-2 py-1 text-xs font-semibold rounded-md ${availabilityStyles[availability]}`}>
        {availabilityLabels[availability]}
    </span>
);

const StrategyCard: React.FC<{ strategy: StrategyDefinition; indicators: Record<string, IndicatorDefinition> }> = ({ strategy, indicators }) => {
    const riskLabel = strategy.riskLevel === 'low' ? 'Low' : strategy.riskLevel === 'medium' ? 'Medium' : 'High';
    return (
        <div className="flex flex-col rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-4 shadow-sm">
            <div className="flex items-center justify-between mb-3">
                <h4 className="text-base font-semibold text-gray-900 dark:text-gray-100">{strategy.name}</h4>
                <span className="text-xs px-2 py-1 rounded bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300">Risk level: {riskLabel}</span>
            </div>
            <p className="text-sm text-gray-600 dark:text-gray-300 leading-6 mb-4">{strategy.description}</p>
            <div className="space-y-2 mb-4">
                <p className="text-xs text-gray-500 dark:text-gray-400">Target market: {strategy.targetMarket}</p>
                <div className="text-xs text-gray-500 dark:text-gray-400 flex flex-wrap gap-2">
                    {strategy.indicators.map((indicatorId) => (
                        <span key={indicatorId} className="inline-flex items-center gap-1 px-2 py-1 rounded border border-gray-200 dark:border-gray-600">
                            <CompassIcon className="w-4 h-4 text-indigo-500" />
                            <span>{indicators[indicatorId]?.name ?? indicatorId}</span>
                        </span>
                    ))}
                </div>
            </div>
            <div className="grid grid-cols-3 gap-3 text-sm text-gray-700 dark:text-gray-200">
                <div className="bg-indigo-50/60 dark:bg-indigo-900/20 rounded-md p-3">
                    <p className="text-xs text-indigo-600 dark:text-indigo-300">CAGR</p>
                    <p className="text-base font-semibold">{formatPercent.format(strategy.performance.cagr)}</p>
                </div>
                <div className="bg-rose-50/60 dark:bg-rose-900/20 rounded-md p-3">
                    <p className="text-xs text-rose-600 dark:text-rose-300">Max drawdown</p>
                    <p className="text-base font-semibold">{formatPercent.format(strategy.performance.maxDrawdown)}</p>
                </div>
                <div className="bg-emerald-50/60 dark:bg-emerald-900/20 rounded-md p-3">
                    <p className="text-xs text-emerald-600 dark:text-emerald-300">Sharpe ratio</p>
                    <p className="text-base font-semibold">{formatNumber.format(strategy.performance.sharpe)}</p>
                </div>
            </div>
            <div className="mt-4 text-xs text-gray-500 dark:text-gray-400">
                <p>Evaluation window: {strategy.performance.timeframe}</p>
                {strategy.performance.sampleSize ? <p>Sample size: {strategy.performance.sampleSize}</p> : null}
            </div>
        </div>
    );
};

export const IndicatorExplorer: React.FC<IndicatorExplorerProps> = ({ onBack }) => {
    const [snapshot, setSnapshot] = useState<IndicatorExplorerSnapshot | null>(null);
    const [isLoading, setIsLoading] = useState<boolean>(true);
    const [error, setError] = useState<string | null>(null);
    const [searchQuery, setSearchQuery] = useState('');
    const [categoryFilter, setCategoryFilter] = useState<string>('All categories');
    const [timeframeFilter, setTimeframeFilter] = useState<string>('All timeframes');
    const [availabilityFilter, setAvailabilityFilter] = useState<'all' | IndicatorAvailability>('all');

    useEffect(() => {
        const controller = new AbortController();
        const load = async () => {
            try {
                setIsLoading(true);
                const data = await fetchIndicatorExplorerSnapshot(controller.signal);
                if (!controller.signal.aborted) {
                    setSnapshot(data);
                    setError(null);
                }
            } catch (err) {
                if (!controller.signal.aborted) {
                    console.error('Failed to load indicator explorer snapshot', err);
                    setError('Unable to load the signal catalog.');
                }
            } finally {
                if (!controller.signal.aborted) {
                    setIsLoading(false);
                }
            }
        };
        load();
        return () => controller.abort();
    }, []);

    const indicatorMap = useMemo<Record<string, IndicatorDefinition>>(() => {
        if (!snapshot) {
            return {};
        }
        return snapshot.indicators.reduce<Record<string, IndicatorDefinition>>((acc, indicator) => {
            acc[indicator.id] = indicator;
            return acc;
        }, {});
    }, [snapshot]);

    const categories = useMemo(() => {
        if (!snapshot) {
            return ['All categories'];
        }
        const unique = new Set(snapshot.indicators.map((indicator) => indicator.category));
        return ['All categories', ...Array.from(unique)];
    }, [snapshot]);

    const timeframes = useMemo(() => {
        if (!snapshot) {
            return ['All timeframes'];
        }
        const unique = new Set(snapshot.indicators.flatMap((indicator) => indicator.defaultTimeframes));
        return ['All timeframes', ...Array.from(unique)];
    }, [snapshot]);

    const filteredIndicators = useMemo(() => {
        if (!snapshot) {
            return [];
        }

        return snapshot.indicators
            .filter((indicator) => matchesSearch(indicator, searchQuery))
            .filter((indicator) => (categoryFilter === 'All categories' ? true : indicator.category === categoryFilter))
            .filter((indicator) => (timeframeFilter === 'All timeframes' ? true : indicator.defaultTimeframes.includes(timeframeFilter)))
            .filter((indicator) => (availabilityFilter === 'all' ? true : indicator.availability === availabilityFilter))
            .sort((a, b) => a.name.localeCompare(b.name, 'en'));
    }, [snapshot, searchQuery, categoryFilter, timeframeFilter, availabilityFilter]);

    return (
        <div className="flex flex-col h-full bg-gray-100 dark:bg-gray-900 overflow-hidden">
            <header className="flex-shrink-0 bg-white dark:bg-gray-800 border-b dark:border-gray-700 p-4 flex items-center justify-between">
                <div className="flex items-center space-x-4 rtl:space-x-reverse">
                    <button onClick={onBack} className="p-2 rounded-full hover:bg-gray-200 dark:hover:bg-gray-700" aria-label="Back">
                        <ArrowLeftIcon className="w-6 h-6 rtl:rotate-180" />
                    </button>
                    <div>
                        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Signal Explorer</h1>
                        <p className="text-sm text-gray-500 dark:text-gray-400">Browse categorized signals and fusion strategies.</p>
                    </div>
                </div>
                {snapshot ? (
                    <div className="text-xs text-gray-500 dark:text-gray-400 space-y-1 text-right rtl:text-left">
                        <p>Updated: {formatDateTime.format(new Date(snapshot.updatedAt))}</p>
                        {snapshot.datasetVersion ? <p>Dataset version: {snapshot.datasetVersion}</p> : null}
                    </div>
                ) : null}
            </header>

            <main className="flex-1 overflow-y-auto p-4 space-y-6">
                <section className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 p-4 shadow-sm">
                    <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 mb-4">
                        <div>
                            <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100 flex items-center gap-2">
                                <CompassIcon className="w-6 h-6 text-indigo-500" />
                                Market Signal Library
                            </h2>
                            <p className="text-xs text-gray-500 dark:text-gray-400">
                                Search, filter, and discover signals to plan market analysis.
                            </p>
                        </div>
                        {snapshot ? (
                            <div className="flex gap-4 text-sm text-gray-600 dark:text-gray-300">
                                <span className="flex flex-col text-center">
                                    <strong className="text-lg text-indigo-600 dark:text-indigo-300">{snapshot.indicators.length}</strong>
                                    <span>Active signals</span>
                                </span>
                                <span className="flex flex-col text-center">
                                    <strong className="text-lg text-emerald-600 dark:text-emerald-300">{snapshot.strategies.length}</strong>
                                    <span>Fusion strategies</span>
                                </span>
                            </div>
                        ) : null}
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3 mb-4">
                        <div className="relative">
                            <SearchIcon className="absolute right-3 rtl:left-3 rtl:right-auto top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                            <input
                                type="search"
                                value={searchQuery}
                                onChange={(event) => setSearchQuery(event.target.value)}
                                placeholder="Search by name, description, or tag..."
                                className="w-full bg-gray-100 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-md py-2 pr-10 rtl:pl-10 rtl:pr-4 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                            />
                        </div>
                        <select
                            value={categoryFilter}
                            onChange={(event) => setCategoryFilter(event.target.value)}
                            className="bg-gray-100 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-md py-2 px-3 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                        >
                            {categories.map((category) => (
                                <option key={category} value={category}>{category}</option>
                            ))}
                        </select>
                        <select
                            value={timeframeFilter}
                            onChange={(event) => setTimeframeFilter(event.target.value)}
                            className="bg-gray-100 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-md py-2 px-3 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                        >
                            {timeframes.map((timeframe) => (
                                <option key={timeframe} value={timeframe}>{timeframe}</option>
                            ))}
                        </select>
                        <select
                            value={availabilityFilter}
                            onChange={(event) => setAvailabilityFilter(event.target.value as IndicatorAvailability | 'all')}
                            className="bg-gray-100 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-md py-2 px-3 text-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                        >
                            <option value="all">All availability states</option>
                            <option value="stable">Stable</option>
                            <option value="beta">Beta</option>
                            <option value="experimental">Experimental</option>
                        </select>
                    </div>

                    {isLoading ? (
                        <LoadingSkeleton />
                    ) : error ? (
                        <div className="rounded-md border border-red-200 dark:border-red-700 bg-red-50 dark:bg-red-900/30 p-4 text-sm text-red-700 dark:text-red-200">
                            {error}
                        </div>
                    ) : (
                        <div className="overflow-x-auto">
                            <table className="min-w-full divide-y divide-gray-200 dark:divide-gray-700 text-sm">
                                <thead className="bg-gray-50 dark:bg-gray-900">
                                    <tr className="text-xs uppercase text-gray-500 dark:text-gray-400">
                                        <th scope="col" className="px-4 py-3 text-right rtl:text-left font-medium">Signal name</th>
                                        <th scope="col" className="px-4 py-3 text-right rtl:text-left font-medium">Category</th>
                                        <th scope="col" className="px-4 py-3 text-right rtl:text-left font-medium">Timeframes</th>
                                        <th scope="col" className="px-4 py-3 text-right rtl:text-left font-medium">Signal types</th>
                                        <th scope="col" className="px-4 py-3 text-right rtl:text-left font-medium">Availability</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                                    {filteredIndicators.map((indicator) => (
                                        <tr key={indicator.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/60 transition-colors">
                                            <td className="px-4 py-3 align-top">
                                                <div className="flex flex-col gap-1">
                                                    <span className="text-sm font-semibold text-gray-900 dark:text-gray-100">{indicator.name}</span>
                                                    <span className="text-xs text-gray-500 dark:text-gray-400 leading-5">{indicator.description}</span>
                                                    <div className="flex flex-wrap gap-2 mt-1">
                                                        {indicator.tags.map((tag) => (
                                                            <span key={tag} className="inline-flex items-center rounded bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-200 px-2 py-0.5 text-[11px]">
                                                                #{tag}
                                                            </span>
                                                        ))}
                                                    </div>
                                                </div>
                                            </td>
                                            <td className="px-4 py-3 align-top text-sm text-gray-700 dark:text-gray-200">{indicator.category}</td>
                                            <td className="px-4 py-3 align-top">
                                                <div className="flex flex-wrap gap-2 text-xs text-gray-600 dark:text-gray-300">
                                                    {indicator.defaultTimeframes.map((tf) => (
                                                        <span key={tf} className="px-2 py-1 bg-gray-100 dark:bg-gray-900 rounded-md border border-gray-200 dark:border-gray-700">
                                                            {tf}
                                                        </span>
                                                    ))}
                                                </div>
                                            </td>
                                            <td className="px-4 py-3 align-top text-xs text-gray-600 dark:text-gray-300">
                                                <div className="flex flex-wrap gap-2">
                                                    {indicator.signalTypes.map((type) => (
                                                        <span key={type} className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700">
                                                            <ChartBarIcon className="w-4 h-4 text-slate-500" />
                                                            {type}
                                                        </span>
                                                    ))}
                                                </div>
                                            </td>
                                            <td className="px-4 py-3 align-top"><AvailabilityBadge availability={indicator.availability} /></td>
                                        </tr>
                                    ))}

                                    {filteredIndicators.length === 0 ? (
                                        <tr>
                                            <td colSpan={5} className="px-4 py-6 text-center text-sm text-gray-500 dark:text-gray-400">
                                                No signals match the current filters.
                                            </td>
                                        </tr>
                                    ) : null}
                                </tbody>
                            </table>
                        </div>
                    )}
                </section>

                <section className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 p-4 shadow-sm">
                    <div className="flex items-center justify-between mb-4">
                        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Suggested fusion strategies</h3>
                        <p className="text-xs text-gray-500 dark:text-gray-400">A curated set of fusion strategies to accelerate market analysis.</p>
                    </div>
                    {isLoading ? (
                        <LoadingSkeleton />
                    ) : error ? (
                        <div className="rounded-md border border-red-200 dark:border-red-700 bg-red-50 dark:bg-red-900/30 p-4 text-sm text-red-700 dark:text-red-200">
                            Unable to display strategies because of the error above.
                        </div>
                    ) : snapshot ? (
                        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                            {snapshot.strategies.map((strategy) => (
                                <StrategyCard key={strategy.id} strategy={strategy} indicators={indicatorMap} />
                            ))}
                        </div>
                    ) : null}
                </section>
            </main>
        </div>
    );
};
