import axiosClient from './axiosClient';

const AI_REQUEST_TIMEOUT_MS = 30000;

/**
 * Production builds ALWAYS use the live FastAPI backend.
 * In local development/tests, mock mode is disabled by default and only enabled
 * when VITE_AI_USE_MOCK is explicitly set to 'true'.
 *
 * IMPORTANT: Never place Groq API keys or LLM secrets in frontend code
 * or Vite environment variables.
 */
export function isAiMockMode() {
  if (import.meta.env.PROD) {
    return false;
  }
  const flag = import.meta.env.VITE_AI_USE_MOCK;
  if (flag === undefined || flag === null || flag === '') {
    return false;
  }
  return String(flag).toLowerCase() === 'true';
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Send a chat question to the AI scholarship assistant.
 * Backend contract: POST /api/v1/ai/chat
 *
 * @param {Object} params
 * @param {string} params.message - User question text (1-2000 chars)
 * @param {Array<{role: 'user'|'assistant', content: string}>} [params.context]
 *   Optional ephemeral current-session messages only (no persistent storage).
 */
export async function sendAiChatMessage({ message, context = [] }) {
  if (!import.meta.env.PROD && isAiMockMode()) {
    await wait(350);
    const { buildMockChatResponse } = await import('./aiMockData');
    return buildMockChatResponse(message);
  }

  const sanitizedContext = Array.isArray(context)
    ? context
        .filter(
          (item) =>
            item &&
            (item.role === 'user' || item.role === 'assistant') &&
            typeof item.content === 'string' &&
            item.content.trim().length > 0,
        )
        .slice(-6)
        .map((item) => ({
          role: item.role,
          content: item.content.trim().slice(0, 2000),
        }))
    : [];

  const { data } = await axiosClient.post(
    '/ai/chat',
    {
      message: String(message || '').trim(),
      context: sanitizedContext,
    },
    { timeout: AI_REQUEST_TIMEOUT_MS },
  );
  return data;
}

/**
 * Fetch personalized AI scholarship recommendations for the authenticated student.
 * Backend contract: GET /api/v1/ai/recommendations
 */
export async function getAiRecommendations() {
  if (!import.meta.env.PROD && isAiMockMode()) {
    await wait(300);
    const { buildMockRecommendationsResponse } = await import('./aiMockData');
    return buildMockRecommendationsResponse(false);
  }

  const { data } = await axiosClient.get('/ai/recommendations');
  return data;
}

/**
 * Request newly computed personalized recommendations.
 * Backend contract: POST /api/v1/ai/recommendations/refresh
 */
export async function refreshAiRecommendations() {
  if (!import.meta.env.PROD && isAiMockMode()) {
    await wait(450);
    const { buildMockRecommendationsResponse } = await import('./aiMockData');
    return buildMockRecommendationsResponse(true);
  }

  const { data } = await axiosClient.post('/ai/recommendations/refresh', undefined, {
    timeout: AI_REQUEST_TIMEOUT_MS,
  });
  return data;
}
