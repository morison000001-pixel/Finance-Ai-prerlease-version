import { apiClient } from './apiClient';
import { createGuardrailApi } from './api/guardrailApi';

export const guardrailApi = createGuardrailApi(apiClient);
