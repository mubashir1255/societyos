# DPO Cortex VoiceDesk integration

VoiceDesk is future integration work. It must call the authenticated permission-checked API/service layer, never query MySQL directly.

Tools can read the caller's outstanding invoices, submit a complaint, create an authorised visitor pass or request a booking. Bind every tool invocation to a verified user session and society. Require explicit confirmation for money/access-sensitive changes. The backend remains responsible for permissions, relation scope, booking conflicts, pass validity and audit records.

Do not include CNIC, private documents, database credentials or unrestricted record dumps in model prompts. Add a dedicated narrow tool API, replay protection and user-facing confirmation records before activating a voice provider.
