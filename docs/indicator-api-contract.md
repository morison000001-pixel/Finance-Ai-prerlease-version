# Indicator & Strategy Catalog Contract

_Last updated: 2025-10-25_

این سند دامنه‌ی داده، قراردادهای API و الزامات UI برای مصرف کاتالوگ اندیکاتورها و استراتژی‌های ta4j در اکوسیستم Finance AI را مشخص می‌کند. هدف، هم‌ترازی میان سرویس جاوا (ta4j)، ارکستریتور پایتون و رابط کاربری React است تا هر سه لایه با یک قرارداد مشترک توسعه یابند.

---

## 1. دامنه و فهرست دارایی‌ها

### 1.1 اندیکاتورها

| کلید | نام | دسته‌بندی | توضیح کوتاه | تایم‌فریم‌های پیش‌فرض | سیگنال‌ها | وضعیت | دیتاست/منبع |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ta.sma_cross.v1` | تقاطع میانگین متحرک | روند | تشخیص تغییر روند با تقاطع میانگین‌های ساده | 1H, 4H, 1D | bullish_breakout, bearish_reversal | stable | ohlcv.core |
| `ta.macd_press.v2` | فشار MACD | مومنتوم | تحلیل واگرایی هیستوگرام MACD جهت سنجش فشردگی | 4H, 1D | momentum_squeeze | beta | indicator.macd_enhanced |
| `ta.rsi_regime.v1` | ریژیم RSI تطبیقی | نوسان‌گیر | RSI پویا با تنظیم آستانه بر اساس محیط نوسان | 1H, 1D | mean_reversion | stable | indicator.rsi_regime |
| `ml.sequence_break.v1` | شکست دنباله‌ای ML | هوش مصنوعی | LSTM برای تشخیص شکست ساختار | 15M, 1H | breakout, structure_break | experimental | ml.sequence_break |
| `psy.relief_index.v1` | شاخص رهایی احساسات | روانشناسی بازار | ترکیب داده احساسات و شبکه‌های اجتماعی | 1D | sentiment_extreme | beta | telemetry.sentiment |
| `fusion.signal_matrix.v1` | ماتریس فیوژن سیگنال | فیوژن | ترکیب سیگنال‌های تکنیکال و احساسات با وزن‌دهی پویا | 4H, 1D | fusion_score | stable | fusion.core |

**متادیتای استاندارد اندیکاتور**
- `id: string` — شناسه یکتا
- `name: string` — نام نمایشی (i18n-aware)
- `category: string` — طبقه‌بندی کاربردی (Trend، Momentum، Fusion، ...)
- `description: string` — توضیح مختصر برای UI/مستندات
- `defaultTimeframes: string[]` — تایم‌فریم‌های پیشنهادی (مثلاً 1H, 4H)
- `signalTypes: string[]` — برچسب خروجی‌ها جهت فیلتر/جستجو در UI
- `tags: string[]` — برچسب‌های آزاد (swing, ml, sentiment)
- `availability: "stable" | "beta" | "experimental"`
- `dataset?: string` — نام منبع داده برای رهگیری lineage

### 1.2 استراتژی‌ها

| کلید | نام | توصیف | اندیکاتورهای استفاده‌شده | بازار هدف | ریسک | عملکرد | برچسب‌ها |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `strategy.swing_guard.v1` | سویینگ گارد | سویینگ با SMA و فیوژن ریسک | ta.sma_cross.v1, fusion.signal_matrix.v1 | کریپتو (BTC/ETH) | medium | CAGR 28%, MaxDD -13%, Sharpe 1.9, Samples 340، بازه: Jan 2022–Mar 2024 | swing, risk-balanced |
| `strategy.breakout_shield.v2` | بریک‌اوت شیلد | شکست ساختار با ML + MACD | ml.sequence_break.v1, ta.macd_press.v2 | فارکس (EURUSD/GBPUSD) | high | CAGR 41%, MaxDD -19%, Sharpe 1.6, Samples 220، بازه: 2021–2024 | breakout, ml |
| `strategy.sentiment_buffer.v1` | بافر احساسات | معکوس احساسات + فیوژن ریسک | psy.relief_index.v1, fusion.signal_matrix.v1 | شاخص‌ها (S&P 500) | low | CAGR 18%, MaxDD -7%, Sharpe 2.1, Samples 510، بازه: 2019–2024 | mean-reversion, sentiment |

**متادیتای استاندارد استراتژی**
- `id: string`
- `name: string`
- `description: string`
- `indicators: string[]` — لیست شناسه اندیکاتورها
- `targetMarket: string`
- `riskLevel: "low" | "medium" | "high"`
- `performance: { cagr: number; maxDrawdown: number; sharpe: number; sampleSize?: number; timeframe: string; }`
- `tags: string[]`

---

## 2. قرارداد API

### 2.1 Endpoint
- HTTP `GET /orchestrator/indicators/explore`
- سرویس میزبان: Orchestrator (Python)، در نهایت proxied از سرویس ta4j جاوا
- Auth: TBD (در نسخه فعلی بدون احراز)
- Cache: مجاز به cache کوتاه (60s) در UI

### 2.2 Query Parameters (پیشنهادی برای آینده)
- `category` — فیلتر سمت سرور بر روی دسته‌بندی
- `availability` — stable/beta/experimental
- `timeframe` — برای انتخاب تایم‌فریم خاص
- `search` — جستجوی full-text
- پارامترها در نسخه اول اختیاری‌اند؛ UI فیلتر را در کلاینت انجام می‌دهد

### 2.3 Response JSON
```json
{
  "updatedAt": "2025-03-12T12:34:56.000Z",
  "datasetVersion": "catalog-2025.1",
  "indicators": [
    {
      "id": "ta.sma_cross.v1",
      "name": "تقاطع میانگین متحرک",
      "category": "روند",
      "description": "تشخیص تغییر روند...",
      "defaultTimeframes": ["1H", "4H", "1D"],
      "signalTypes": ["bullish_breakout", "bearish_reversal"],
      "tags": ["trend", "momentum", "swing"],
      "availability": "stable",
      "dataset": "ohlcv.core"
    }
  ],
  "strategies": [
    {
      "id": "strategy.swing_guard.v1",
      "name": "سویینگ گارد",
      "description": "استراتژی سویینگ مبتنی بر...",
      "indicators": ["ta.sma_cross.v1", "fusion.signal_matrix.v1"],
      "targetMarket": "کریپتو - BTC/ETH",
      "riskLevel": "medium",
      "performance": {
        "cagr": 0.28,
        "maxDrawdown": -0.13,
        "sharpe": 1.9,
        "sampleSize": 340,
        "timeframe": "Jan 2022 - Mar 2024"
      },
      "tags": ["swing", "risk-balanced"]
    }
  ]
}
```

### 2.4 Error Contract
- حالت‌های محتمل:
  - 404 در صورت نبود داده (بدون اندیکاتور)
  - 502/503 در صورت عدم دسترسی به سرویس ta4j
  - JSON خطا سازگار با `ApiErrorPayload` در frontend: `{ "statusCode": number, "message": string, "details"?: string }`

---

## 3. نیازمندی‌های Orchestrator

1. **منبع داده**: سرویس ta4j باید endpoint مشابه `GET /catalog/indicators` بازگرداند تا ارکستریتور آن را sync کند.
2. **همگام‌سازی**: ماژول پایتونی (Stage 3) باید:
   - پاسخ سرویس جاوا را تبدیل به ساختار فوق کند
   - `indicator_registry.yaml` یا ذخیره‌سازی جایگزین را به‌روزرسانی کند
   - متادیتا را برای plan builder و intent router قابل مصرف کند
3. **Cache & Versioning**: `datasetVersion` و `updatedAt` برای اطمینان از همگام‌سازی دقیق استفاده می‌شود. ارکستریتور در صورت عدم تغییر نسخه می‌تواند از cache استفاده کند.
4. **Fallback**: در صورت عدم دسترسی، باید داده‌ی mock یا snapshot آخر را بازگرداند تا UI بدون خطا بماند (flag `cached` یا `staleData` برای آینده).

---

## 4. نیازمندی‌های UI (React)

- **فیلترها**: جستجو (full text)، دسته‌بندی، تایم‌فریم، وضعیت (stable/beta/experimental)
- **i18n**: تمامی زمینه‌ها باید امکان ترجمه (fa-IR و en-US) داشته باشند. سرویس باید قابلیت برگرداندن عنوان/توضیح به زبان‌های مختلف را فراهم کند (پیشنهاد: `nameLocalized` در آینده یا سرویس ترجمه).
- **افزونگی متادیتا**: برای ارائه‌ی توضیحات tooltip / modal، فیلدهای `description`, `tags`, `signalTypes` کافی‌اند. برای نمایش نمودارهای آینده، باید endpoint‌های اجرایی سیگنال (گام ۴) داده‌ی نمونه برگردانند.
- **قابلیت بی‌واسطه**: در صورت استفاده از mock (عدم اتصال به سرویس)، UI باید با `buildIndicatorExplorerMock` دادهٔ نمایشی داشته باشد و طبیعتاً badge ها تفاوت محیط را نشان دهند.

---

## 5. وابستگی به گام‌های بعدی

- **گام ۲ (سرویس جاوا)**: با این قرارداد باید endpoint های ta4j تنظیم شوند:
  - `GET /catalog/indicators` → داده متادیتا فوق
  - `POST /signals/execute` (توصیه برای گام ۴) → اجرای اندیکاتور/استراتژی با پارامترها
  - تست‌های Maven برای صحت JSON Schema
- **گام ۳ (همگام‌سازی)**: کلاینت پایتون/Node باید `IndicatorExplorerSnapshot` را بگیرد، کش کند و خروجی را در orchestrator منتشر کند.
- **گام ۴ (AI و UI)**: UI اکنون فهرست را نمایش می‌دهد؛ برای اکشن‌های تعاملی لازم است endpointهای اجرای سیگنال‌ها و prompt templates توسعه یابند.
- **گام ۵ (خودکارسازی)**: CI باید کمینه شامل `mvn test`, `pytest`, `npm run lint`, `npm run build` و در صورت امکان contract-test مشترک باشد. Telemetry از orchestrator ثبت می‌شود.

---

## 6. TODO برای تکمیل گام ۱

- [ ] تأیید تیم ta4j بر روی فیلدهای قرارداد (مخصوصاً نام دسته‌ها و signalTypes)
- [ ] تعیین سیاست localization (کلید JSON یا سرویس ترجمه)
- [ ] نهایی‌سازی استراتژی error handling (کدهای HTTP و payload)
- [ ] مستندسازی پارامترهای endpoint اجرای سیگنال (برای گام ۴)
