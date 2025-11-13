import { GoogleGenAI } from '@google/genai';
import type { Message } from '../types';
import { Sender } from '../types';

const apiKey = import.meta.env.VITE_LLM_API_KEY;
if (!apiKey) {
  console.warn('VITE_LLM_API_KEY is not set. Falling back to mock responses.');
}

const ai = apiKey ? new GoogleGenAI({ apiKey }) : null;

const model = import.meta.env.VITE_LLM_MODEL ?? 'cloud-finance-copilot';

export const getLLMResponse = async (history: Message[]): Promise<string> => {
  try {
    if (history.length === 0) {
        return "Please ask your question.";
    }

    const contents = history.map(m => ({
      role: m.sender === Sender.User ? 'user' : 'model',
      parts: [{ text: m.text }],
    }));

    if (!ai) {
      return 'LLM service is unavailable because no API key is configured.';
    }

    const response = await ai.models.generateContent({
      model: model,
      contents: contents,
      config: {
        systemInstruction: "You are a helpful assistant for a financial trading application.",
      }
    });

    return response.text ?? 'Unable to respond at the moment. Please try again later.';
  } catch (error) {
    console.error("Error fetching from LLM API:", error);
    return "Unable to respond at the moment. Please try again later.";
  }
};
