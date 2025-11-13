import React from 'react';
import { DownloadableFile } from '../../types';
import { Card } from './Card';
import { ChartIcon, CsvIcon, DownloadIcon, ReportIcon } from '../icons';

interface DownloadCardProps {
    files: DownloadableFile[];
}

const resolveIcon = (type: DownloadableFile['type']) => {
    switch (type) {
        case 'CSV':
            return <CsvIcon className="w-5 h-5 text-green-500" />;
        case 'Chart':
            return <ChartIcon className="w-5 h-5 text-blue-500" />;
        case 'Report':
            return <ReportIcon className="w-5 h-5 text-purple-500" />;
        default:
            return null;
    }
};

export const DownloadCard: React.FC<DownloadCardProps> = ({ files }) => (
    <Card title="Download Artifacts" icon={<DownloadIcon className="w-5 h-5 text-gray-500" />}>
        <ul className="space-y-2">
            {files.map((file) => (
                <li key={file.name} className="flex items-center justify-between p-2 rounded-md bg-gray-100 dark:bg-gray-700/50">
                    <div className="flex items-center space-x-2 rtl:space-x-reverse">
                        {resolveIcon(file.type)}
                        <span className="font-medium">{file.name}</span>
                    </div>
                    <a
                        href={file.url}
                        download={file.name}
                        className="text-indigo-600 hover:text-indigo-500 dark:text-indigo-400 dark:hover:text-indigo-300 text-sm font-semibold"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        Download
                    </a>
                </li>
            ))}
        </ul>
    </Card>
);
