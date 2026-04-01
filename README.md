# AI Usage Tracker for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![Version](https://img.shields.io/badge/version-0.0.1-blue.svg)](https://github.com/YOUR_USER/hacs-ai-usage-tracker/releases)

Track your **token consumption and API costs** for AI providers directly in Home Assistant — with per-model sensors, daily totals, and a clean multi-step setup flow.

> ⚠️ **Test release** – v0.0.1 is an early development version. Expect bugs and breaking changes.

---

## Supported Providers

| Provider | Token Sensors | Cost Sensor | Per-Model | Extra Sensors |
|---|---|---|---|---|
| **Anthropic (Claude)** | ✅ Input / Output | ✅ USD | ✅ | Cache Read & Creation Tokens |
| **OpenAI (GPT)** | ✅ Input / Output | ✅ USD | ✅ | — |
| **DeepSeek** | ❌ No public usage API | ❌ | ❌ | Account Balance (USD + CNY) |
| **Google Gemini** | ❌ No public usage API | ❌ | ❌ | — |

---

## Sensors

For providers with a usage API (Anthropic, OpenAI), the following sensors are created:

- **Input Tokens Today** – total uncached input tokens
- **Output Tokens Today** – total output tokens
- **Requests Today** – number of API calls
- **Cost Today (USD)** – estimated cost for the day

Plus **per-model sensors** for each model you select during setup, e.g.:
- `sensor.anthropic_claude_claude_opus_4_6_input_tokens_today`
- `sensor.openai_gpt_gpt_4o_output_tokens_today`

All aggregate sensors include a `by_model` attribute with a full breakdown.

### Anthropic extras
- **Cache Read Tokens Today**
- **Cache Creation Tokens Today**

### DeepSeek extras
- **Account Balance (USD)**
- **Account Balance (CNY)**

---

## Requirements

| Provider | Key type | Where to get it |
|---|---|---|
| Anthropic | **Admin API Key** (`sk-ant-admin...`) | [console.anthropic.com/settings/admin-keys](https://console.anthropic.com/settings/admin-keys) |
| OpenAI | API Key with **Usage read** permission | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| DeepSeek | API Key | [platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys) |
| Google Gemini | API Key | [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey) |

> **Note for Anthropic:** The standard API key (`sk-ant-api...`) is **not** sufficient. You need an Admin Key (`sk-ant-admin...`), which requires an Anthropic organization account.

---

## Installation via HACS

1. In Home Assistant: **HACS → ⋮ → Custom repositories**
2. Add `https://github.com/YOUR_USER/hacs-ai-usage-tracker` as type **Integration**
3. Install **AI Usage Tracker** from HACS
4. Restart Home Assistant
5. Go to **Settings → Devices & Services → Add Integration → AI Usage Tracker**

---

## Setup Flow

The config flow runs in three steps:

**Step 1** – Select a provider from the list
**Step 2** – Enter and validate your API key
**Step 3** – Choose which models should get individual sensors (optional)

To add multiple providers, run the integration setup again for each one.

---

## Adding a New Provider

The integration uses a provider plugin system. To add a new provider (e.g. Mistral):

1. Create `custom_components/ai_usage_tracker/providers/mistral.py`
2. Subclass `BaseProvider` and implement `validate_key`, `fetch_usage`, `fetch_models`
3. Add `MistralProvider` to the list in `providers/__init__.py`

See `providers/base.py` for full documentation and `providers/openai.py` as a reference implementation.

---

## Update Interval

Data is refreshed every **5 minutes** by default. All sensors show today's cumulative totals (reset at midnight UTC).

---

## License

MIT
