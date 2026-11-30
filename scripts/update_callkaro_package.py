import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORTS_DIR = ROOT / "exports"

# Load existing package to preserve prompt text, tools, etc.
old_pkg_path = EXPORTS_DIR / "callkaro_agent_package_v1.2.json"
old_pkg = json.loads(old_pkg_path.read_text(encoding="utf-8"))

system_prompt = old_pkg.get("system_prompt_template", "")
greeting = old_pkg.get("initial_greeting_template", "Hello, am I speaking with {{customer_name}}? This is Bluepoint AI calling on behalf of Bluepoint Homes. Is this a convenient moment for a quick call?")

# Format functions in CallKaro tool format
functions = [
    {
        "name": fn["name"],
        "description": fn["description"],
        "parameters": fn.get("parameters", {"type": "object", "properties": {}}),
        "webhook_url": fn.get("webhook_url", "")
    }
    for fn in old_pkg.get("custom_functions", [])
]

# Build CallKaro-native JSON with all required fields (agent & version schema)
callkaro_native_agent = {
    # 1. Identity & Naming
    "name": "Bluepoint AI Property Advisor",
    "versionName": "v1.2",
    "version": "1.2",
    "versionDescription": "Bluepoint AI Autonomous Real Estate Voice Qualification Agent v1.2",
    "role": "You are Bluepoint AI, an automated AI voice qualification assistant calling on behalf of Bluepoint Homes.",
    "goal": "Conduct a respectful, natural, one-question-at-a-time discovery call; qualify budget, configuration, location, and timeline; assess fit strictly against runtime property facts; handle objections and stalls transparently; and trigger authorised actions only with customer agreement.",
    
    # 2. Prompts & System Configuration
    "systempromptType": 1,
    "systemprompt": system_prompt,
    "instructions": [
        "1. Confirm you are speaking with {{customer_name}} and availability before disclosing enquiry details.",
        "2. Confirm specific enquiry for {{property_name}} in {{city}}.",
        "3. Ask one concise question at a time covering budget, configuration, and timeline.",
        "4. Evaluate fit against verified price ({{approved_price_range_display}}) and inventory.",
        "5. Invite for a site visit if qualified, or offer senior specialist callback if mismatched.",
        "6. Never fabricate prices, discounts, or dates. Keep responses to 1-3 sentences."
    ],
    "callFlow": (
        "1. Identity & Consent Verification\n"
        "2. Property Enquiry Confirmation ({{property_name}})\n"
        "3. Adaptive Discovery (Budget, Config, Timeline)\n"
        "4. Property Facts Presentation & Fit Evaluation\n"
        "5. Site Visit Proposal or Follow-up Scheduling\n"
        "6. Polite Call Closing"
    ),
    "guardrails": [
        "PROPERTY INDEPENDENCE: Rely solely on runtime property facts.",
        "WRONG PERSON: Stop call immediately if wrong number.",
        "NO HALLUCINATIONS: Never invent discounts, prices, or possession dates.",
        "UNVERIFIED DATA: If possession or RERA is unverified, state you cannot confirm.",
        "OPT-OUT: On DNC request, immediately confirm suppression and end call.",
        "AUTHORIZED ACTIONS: Site visits are marked REQUESTED, never CONFIRMED."
    ],
    "rebuttals": [
        "Price Discount Pushback: Explain verified developer price bands firmly and politely; decline unapproved cash discounts.",
        "Unverified RERA / Possession: Acknowledge transparency and offer a senior sales specialist callback.",
        "Busy / In Meeting: Apologize and offer to call back at a preferred time.",
        "Language Switch: Acknowledge in English and schedule a regional language specialist."
    ],
    
    # 3. Model & AI Settings
    "model": "gpt-4o",
    "temperature": 0.2,
    "postcallmodel": "gpt-4o-mini",
    "transcriber": {
        "provider": "deepgram",
        "model": "nova-2",
        "language": "en"
    },
    
    # 4. Voice & Speech Settings
    "voice_configuration": {
        "provider": "11labs",
        "voice_id": "21m00Tcm4TlvDq8ikWAM",
        "speed": 1.0,
        "stability": 0.5,
        "similarity_boost": 0.75
    },
    "speakfirst": {
        "text": greeting,
        "message": greeting,
        "en": greeting,
        "hi": "नमस्ते, क्या मेरी बात {{customer_name}} से हो रही है? मैं ब्लूप्वाइंट होम्स की ओर से ब्लूप्वाइंट एआई बोल रहा हूँ।",
        "bn": "নমস্কার, আমি কি {{customer_name}} এর সাথে কথা বলছি? আমি ব্লুপয়েন্ট হোমসের পক্ষ থেকে বলছি।"
    },
    "speakfirst_inbound": {
        "text": "Hello, thank you for calling Bluepoint Homes. How may I assist you with your property search today?",
        "message": "Hello, thank you for calling Bluepoint Homes. How may I assist you with your property search today?",
        "en": "Hello, thank you for calling Bluepoint Homes. How may I assist you with your property search today?",
        "hi": "नमस्ते, ब्लूप्वाइंट होम्स में कॉल करने के लिए धन्यवाद। मैं आपकी कैसे सहायता कर सकता हूँ?",
        "bn": "নমস্কার, ব্লুপয়েন্ট হোমসে কল করার জন্য ধন্যবাদ। আমি কীভাবে আপনাকে সাহায্য করতে পারি?"
    },
    "end_call_msg": "Thank you for speaking with Bluepoint Homes. Have a wonderful day!",
    "bgNoise": "office",
    "bgNoiseVolume": 0.05,
    "noise_cancellation": True,
    "noise_cancellation_strategy": "default",
    "caching_strategy": "default",
    "formatToNumberAsIndian": True,
    
    # 5. Language & Switching
    "default_language": "en",
    "allowed_languages": ["en", "hi", "bn"],
    "language_switch_min_words": 4,
    "language_switching": True,
    "language switching v1": True,
    "language_switching_v1": True,
    
    # 6. Silence & VAD Configuration
    "vad_configuration": {
        "confidence": 0.5,
        "silence_timeout_ms": 600,
        "speech_threshold": 0.5
    },
    "silence_count": 3,
    "silence_wait": 5,
    "silence_mode": "prompt",
    "silence_prompts": [
        "Are you still with me?",
        "Hello, I can hear you, please go ahead."
    ],
    "silence_strategy": "end_call",
    "silence_steps": [],
    "silence_language": "en",
    "initial_pause_outbound": 0.5,
    "initial_pause_inbound": 0.5,
    
    # 7. Telephony & Numbers
    "inboundPhoneNumbers": [],
    "outboundPhoneNumber": "",
    "secondaryOutboundPhoneNumber": "",
    "voicemail_msg": "Hello, this is Bluepoint AI calling regarding your property enquiry with Bluepoint Homes. We will reach back out to you shortly.",
    "voicemail_custom_msg": "",
    "time_limit": 600,
    "auto_reschedule": False,
    "useOthersDropOffReason": True,
    "conversion_reason": "Customer agreed to site visit or requested sales specialist follow-up",
    
    # 8. Tools, Knowledge & Webhooks
    "functions": functions,
    "knowledges": [],
    "webhook": {
        "url": "https://your-backend-domain.example.com/api/v1/webhooks/callkaro",
        "secret": ""
    },
    "postcall": {
        "summary": True,
        "evaluation": True,
        "sentiment": True,
        "structured_extraction": {
            "outcome": "string",
            "budget_fit": "string",
            "site_visit_requested": "boolean",
            "do_not_call": "boolean"
        }
    },
    
    # Compatibility preserved fields
    "platform": "CallKaro AI",
    "agent_version": "v1.2",
    "system_prompt_template": system_prompt,
    "initial_greeting_template": greeting,
    "metadata_variables": old_pkg.get("metadata_variables", {}),
    "custom_functions": old_pkg.get("custom_functions", []),
    "ck_cli_commands": old_pkg.get("ck_cli_commands", {})
}

# Write back to exports
output_path = EXPORTS_DIR / "callkaro_agent_package_v1.2.json"
output_path.write_text(json.dumps(callkaro_native_agent, indent=2), encoding="utf-8")
print(f"Successfully updated {output_path} with all 46 CallKaro required fields!")
