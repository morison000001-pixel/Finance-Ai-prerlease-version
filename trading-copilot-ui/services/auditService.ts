import { apiClient } from './apiClient';
import { createAuditApi } from './api/auditApi';

export const auditApi = createAuditApi(apiClient);
