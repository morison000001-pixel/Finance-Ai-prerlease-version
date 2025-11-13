import { GoogleGenAI } from '@google/genai';
import type { Message } from '../types';
import { Sender } from '../types';

const apiKey = import.meta.env.VITE_LLM_API_KEY;
if (!apiKey) {
  console.warn('VITE_LLM_API_KEY is not set. Hosted LLM calls will likely fail in production builds.');
}

const ai = new GoogleGenAI({ apiKey });

const model = import.meta.env.VITE_LLM_MODEL ?? 'cloud-finance-copilot';

export const getHostedLLMResponse = async (history: Message[]): Promise<string> => {
  try {
    if (history.length === 0) {
        return "لطفا سوال خود را مطرح کنید.";
    }

    const contents = history.map(m => ({
      role: m.sender === Sender.User ? 'user' : 'model',
      parts: [{ text: m.text }],
    }));

    const response = await ai.models.generateContent({
      model: model,
      contents: contents,
      config: {
        systemInstruction: "You are a helpful assistant for a financial trading application. Respond in Persian.",
      }
    });

    return response.text ?? 'متاسفانه در حال حاضر قادر به پاسخگویی نیستم. لطفا بعدا تلاش کنید.';
  } catch (error) {
    console.error('Error fetching from hosted LLM API:', error);
    return "متاسفانه در حال حاضر قادر به پاسخگویی نیستم. لطفا بعدا تلاش کنید.";
  }
};
