import { DownloadableFile } from '../types';

const encodeCsv = (rows: string[][]): string => {
    const csv = rows.map((row) => row.join(',')).join('\n');
    return `data:text/csv;charset=utf-8,${encodeURIComponent(csv)}`;
};

const buildCsvReport = (symbol: string): DownloadableFile => ({
    name: `${symbol.toLowerCase().replace('/', '_')}_report.csv`,
    type: 'CSV',
    mimeType: 'text/csv',
    url: encodeCsv([
        ['Symbol', 'Strategy', 'Entry'],
        [symbol, 'Mean Reversion', '$3,500'],
    ]),
});

const buildChartImage = (symbol: string): DownloadableFile => {
    // Simple 1x1 PNG placeholder (base64 encoded blue pixel)
    const pngData =
        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGMAAQAABQABDQottAAAAABJRU5ErkJggg==';
    return {
        name: `${symbol.toLowerCase().replace('/', '_')}_chart.png`,
        type: 'Chart',
        mimeType: 'image/png',
        url: pngData,
    };
};

export const buildDownloadArtifacts = (symbol: string): DownloadableFile[] => [
    buildCsvReport(symbol),
    buildChartImage(symbol),
];
