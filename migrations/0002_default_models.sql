-- Measured on the free tier (Nov 2026): gemini-flash-latest frequently returned 503 or hung until
-- timeout, while gemini-flash-lite-latest answered agent steps in ~1-3 s with good tool-calling and
-- scoring quality. Make Flash-Lite the default orchestrator model and Flash the fallback.
-- Only applies if an admin has not already customised the model settings.
update public.app_settings
   set value = '{"chat_model": "gemini-flash-lite-latest", "fast_model": "gemini-flash-latest", "temperature": 0.2}',
       updated_at = now()
 where key = 'model'
   and value = '{"chat_model": "gemini-flash-latest", "fast_model": "gemini-flash-lite-latest", "temperature": 0.2}'::jsonb;
