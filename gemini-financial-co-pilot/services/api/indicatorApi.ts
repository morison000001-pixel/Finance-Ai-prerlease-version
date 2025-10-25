import { apiClient } from '../apiClient';
import { API_ENDPOINTS } from './endpoints';
import type { IndicatorExplorerSnapshot } from '../../types';
import { buildIndicatorExplorerMock } from '../../mocks/indicatorExplorerMock';

export const fetchIndicatorExplorerSnapshot = async (signal?: AbortSignal): Promise<IndicatorExplorerSnapshot> => {
    return apiClient.get<IndicatorExplorerSnapshot>(API_ENDPOINTS.indicatorExplorer, {
        signal,
        fallback: buildIndicatorExplorerMock,
    });
};
