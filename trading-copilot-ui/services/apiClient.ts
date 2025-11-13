import type { ApiErrorPayload } from '../types';

const DEFAULT_TIMEOUT_MS = 15000;
const MOCK_LATENCY_MS = 200;

export interface ApiRequestOptions<T> {
    headers?: Record<string, string>;
    timeoutMs?: number;
    fallback?: () => T | Promise<T>;
    signal?: AbortSignal;
}

export interface ApiClient {
    baseUrl?: string;
    isMocking: boolean;
    get<T>(path: string, options?: ApiRequestOptions<T>): Promise<T>;
    post<T, B>(path: string, body: B, options?: ApiRequestOptions<T>): Promise<T>;
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const parseJson = async <T>(response: Response): Promise<T> => {
    if (response.status === 204) {
        return undefined as T;
    }

    const text = await response.text();
    if (!text) {
        return undefined as T;
    }

    return JSON.parse(text) as T;
};

const buildError = async (response: Response): Promise<ApiErrorPayload> => {
    const fallback: ApiErrorPayload = {
        statusCode: response.status,
        message: response.statusText || 'Unknown API error',
    };

    try {
        const payload = await parseJson<ApiErrorPayload>(response);
        return payload ?? fallback;
    } catch (error) {
        console.warn('Failed to parse error payload', error);
        return fallback;
    }
};

export const createApiClient = (baseUrl = import.meta.env.VITE_API_BASE_URL): ApiClient => {
    const normalizedBaseUrl = baseUrl?.replace(/\/$/, '');
    const isMocking = !normalizedBaseUrl;

    const execute = async <T>(path: string, init: RequestInit, options?: ApiRequestOptions<T>): Promise<T> => {
        const { fallback, timeoutMs = DEFAULT_TIMEOUT_MS, signal } = options ?? {};
        const headers = {
            'Content-Type': 'application/json',
            ...options?.headers,
        };

        if (!normalizedBaseUrl) {
            if (!fallback) {
                throw new Error('API base URL is not configured and no fallback handler was provided.');
            }
            await wait(MOCK_LATENCY_MS);
            return await Promise.resolve(fallback());
        }

        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), timeoutMs);

        try {
            const response = await fetch(`${normalizedBaseUrl}${path}`, {
                ...init,
                headers,
                signal: signal ?? controller.signal,
            });

            if (!response.ok) {
                const errorPayload = await buildError(response);
                const error = new Error(errorPayload.message);
                Object.assign(error, { payload: errorPayload });
                throw error;
            }

            return await parseJson<T>(response);
        } catch (error) {
            if (fallback) {
                console.warn(`Falling back to stubbed response for ${path}`, error);
                await wait(MOCK_LATENCY_MS);
                return await Promise.resolve(fallback());
            }
            throw error;
        } finally {
            clearTimeout(timeout);
        }
    };

    const get = async <T>(path: string, options?: ApiRequestOptions<T>): Promise<T> => {
        return execute<T>(path, { method: 'GET' }, options);
    };

    const post = async <T, B>(path: string, body: B, options?: ApiRequestOptions<T>): Promise<T> => {
        return execute<T>(
            path,
            {
                method: 'POST',
                body: JSON.stringify(body),
            },
            options,
        );
    };

    return {
        baseUrl: normalizedBaseUrl,
        isMocking,
        get,
        post,
    };
};

export const apiClient = createApiClient();
