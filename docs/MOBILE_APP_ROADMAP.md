# Mobile app roadmap

The current responsive HTML application is PWA-ready. A Flutter client is future work.

1. Freeze and document API v1 payloads; add OpenAPI, expiring token/session management and mobile document upload.
2. Build resident screens for dues, payments, passes, complaint comments, bookings, notices and vehicles. Never accept client-supplied society identity as authorization.
3. Build guard screens with camera QR scanning, manual validation and explicit entry/exit actions. Cached gate decisions must not authorize offline access.
4. Add an admin companion app only after web governance workflows are stable.
5. Integrate push notifications with opt-in/device token management and a delivery worker.
6. Validate device loss/token revocation, poor connectivity, accessibility and rate limits.

A browser lacking BarcodeDetector can use the manual token input. No native app binary is included in this ZIP.
