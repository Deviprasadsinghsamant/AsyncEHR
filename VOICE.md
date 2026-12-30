# Voice notes and reviewed clinical suggestions

## Server configuration

The server reads the trusted AI hostname from `AI_SERVICE_HOST`. For local development, place the hostname alone in the ignored `.env.ai` file at the project root. Use the approved service hostname, with no scheme, path or key. The client cannot choose where records are sent. Set `AI_API_KEY` in the ignored local `.env` file. Existing server bindings and consent scopes remain supported. Never commit either file.

When deploying from a trusted workstation, set `$env:AI_SERVICE_HOST = (Get-Content -Raw -LiteralPath .env.ai).Trim()` before running the deployment scripts. Verify the hostname through the clinic's approved configuration. Do not change the vendor or scope without reviewing processing agreements and patient permissions.

## AI chart review in the local demo

From [doctor workspace](http://127.0.0.1:8766/care), search for `9000000119`, open the fictional chart and choose **Consultation**. The isolated demo reads `ai_api_key` from the project-root `.env` on startup. The key stays on the server. Use fictional data only. Revoke any previously exposed key.

1. Tap **Voice & AI** when you are ready to speak. The first time, record the patient's permission for the displayed scope and allow browser microphone access. Subsequent taps start capture immediately. The chart permission is audited and applies across visits and devices. A change of scope requires fresh permission. The arrow next to **Voice & AI** opens the typed-note screen and **Withdraw permission** without starting the microphone. Withdrawal stops future requests and cannot recall sent data.
2. Tap **Stop** to send the recording, or **Cancel** to discard it. Capture ends and sends automatically at 90 seconds. You can also use **Analyse text** from the typed-note screen. Each successfully extracted note fills blank fields, preserves existing entries and automatically requests medicine, lab and imaging suggestions when chart review is enabled. Extraction includes explicit follow-up instructions. The server checks proposed text against the transcript and omits unmatched or repeated fields. Check the original meaning and negation even when a phrase matched. Manual edits alone do not send anything. Check the transcript and extracted fields before enabling saving. Close the review to edit and choose **Review AI draft** to return. **Undo analysis** restores the previous draft.
3. AI receives age, current draft text, tooth observations, proposed tests and medication details, clinical profile, previous written visits and prescriptions with status, corrections, prior findings and written report labels and replies. No billing, private portal notes, contact fields, images or PDF contents are sent for review. Some identifiers in text are masked but free text and audio may still identify people. This is not guaranteed anonymisation. Records exceeding 60 clinical documents or 40,000 bytes are rejected without truncation.
4. **AI** labels identify model-generated candidates. A category can be empty. Check the reason, chart and evidence independently. Local clinic rules and names explicitly dictated have separate labels. The local reference options are available when there is no model result or a dentist selects a specific context. Changing context does not call AI.
5. Review the AI provider’s terms, data retention settings and restrictions on health information. Use fictional cases in the local demo. Confirm appropriate agreements, permission and clinical governance before processing patient data.

## Clinic chart review

The same chart review flow works with Firestore and Cloud Run. Set AI_CHART_REVIEW=yes alongside AI_APPROVED=yes and a server-side AI_API_KEY, or add --chart-review to the enable command below after data review. Omitting the flag on enable selects dictation only. Enabling history changes the patient permission scope. The prompt and output filters cannot reliably detect every contraindication. Verify every candidate independently, including age suitability. No recommendation is automatically added or signed.

## Recording and suggestions

The recording dialog shows a pulsing microphone, elapsed time and a waveform calculated on the device. After three seconds of quiet it flags low input. Browsers without a usable Web Audio analyser still show the timer. Cancel, the close icon and Escape discard an active recording without sending it. Check microphone permission on the actual phone before the first visit.

For a fictional adult, try this without naming a medicine or investigation.

> Chief complaint, pain in the lower right molar for three days. Please suggest some medicines and tests.

The review section provides counts and links to **Prescription** and **Investigations**. Each section contains its own Add buttons. Choosing a pending imported medicine opens a review dialog. Activating a presentation updates the shared clinic catalogue separately and opens the prescription form. Each field supports **Add custom**. Selecting an active presentation opens prescription directions. A test appears only in the visit draft. Nothing is submitted to a laboratory or pharmacy. Undo analysis restores the prior draft. It cannot undo a separately confirmed catalogue activation.

For local reference options, the **Suggestion context** selector sets the same context for both panels. Use it for an ambiguous assessment or when the note contains a request alone. It changes the references displayed without changing the narrative, diagnosing the patient or saving an order. Select **Match the consultation** to return to automatic matching. Clinic rules and dictated names remain separately labelled.

### Sources and limits

- Adult reference cards for temporary toothache relief and post-extraction pain use the [ADA acute dental pain guideline](https://www.ada.org/resources/research/science/evidence-based-dental-research/living-guideline-program/adult-adolescent-pain-management-toothache). The oral ulcer reference is from [SDCEP local analgesics](https://sdcepdentalprescribing.nhs.scot/guidance/ulceration-inflammation/local-analgesics/).
- Chairside and imaging references use [AAE endodontic diagnosis](https://www.aae.org/specialty/wp-content/uploads/sites/2/2017/07/endodonticdiagnosisfall2013.pdf) and [ADA imaging guidance](https://adanews.ada.org/ada-news/2026/january/new-ada-recommendations-confirm-dental-imaging-most-effectively-used-in-moderation). Review examination findings and existing images before considering a new exposure.
- The INR reference is specific to [SDCEP warfarin guidance](https://companion.sdcep.org.uk/management-of-dental-patients-taking-anticoagulants-or-antiplatelet-drugs/treatment-recommendations/warfarin-or-another-vitamin-k-antagonist/). No broad screening panel or antibiotic is suggested by default.

The built-in reference cards are for adults, based on the recorded date of birth. The limited text matching runs in the browser. It can miss spelling variations, negation, other languages, brand names, contraindications and interactions. Some risk terms suppress a standard option. Dictated names and custom rules remain visible independently. The clinician must verify the case, medical history, allergies and current medicines. Review these international references for applicability in India before clinical rollout. The local reference lookup makes no external calls.

Developers can run `node frontend/tests/meter.mjs` for three minutes of loopback testing. Open `http://127.0.0.1:8789/` to test silence and a generated tone, or `http://127.0.0.1:8789/voice` for the consultation with a simulated microphone and mock API responses. Check that Cancel logs no requests, Stop logs one draft and one review, and a simulated review failure preserves the extracted note. Neither page uses the computer microphone or contacts AI.

## Live setup

1. Revoke the previously shared key in the AI provider’s account console. Create a separate replacement for the clinic only. Never place a key in React, chat, a tracked configuration file or a command-line argument.
2. Review AI data handling, the services agreement, the clinic's consent and data processing obligations, and provider quotas. Confirm the appropriate permissions and retention settings before using real information. Keep voice off when external processing is unsuitable. A consent checkbox is not a provider agreement.
3. Use a trusted PowerShell terminal. The first command reads exactly one AI key from the ignored project-root `.env` file. For a hidden terminal prompt instead, omit `--from-env-file`. It enables the Secret Manager API, creates or versions the clinic AI secret and grants the clinic runtime identity access to that secret. Check [Secret Manager pricing](https://cloud.google.com/secret-manager/pricing). Review old versions after rotations. Use the resulting version number instead of `1` in the second command. This deploys a new revision to the named service with a pinned secret reference.

```powershell
.\.venv\Scripts\python.exe -m deploy.voice_secret store --from-env-file
.\.venv\Scripts\python.exe -m deploy.voice_secret enable --service asyncclinic-phones --version 1 --data-review-complete --chart-review
```

Use `--service asyncclinic` for the private staff site. To stop processing on the phone site, run `.\.venv\Scripts\python.exe deploy\voice_secret.py disable --service asyncclinic-phones`. Revoke compromised keys through the AI provider’s console. Public availability is controlled separately in [phone access](PHONE-ACCESS.md).

## Usage and limits

- A signed-in dentist opens a chart and starts a consultation. Confirm permission. Dictate only the necessary clinical information without names or identifying details. Never record a room or an unrelated conversation. Use **Stop** to send or **Cancel** to discard.
- The recording stops at 90 seconds. The server accepts a maximum of 4 MiB and reserves at most 30 attempts per clinic per IST day. Audio uses two provider calls per successful note. Typed input uses one. Enabling chart review adds one model request per chart review, with a separate limit of 30 reviews per clinic per IST day. Typing never triggers a call by itself. These limits do not guarantee free use. Rates and account quotas vary. Check billing before activation.
- The server sends audio to AI speech recognition. Before structured extraction, the server attempts to mask the chart name, birth date, emails and long numbers in the transcript or typed note. This cannot fully de-identify speech or text. When chart review is enabled a separate request includes the current consultation and relevant written clinical history described above. Spoken identifying details would still reach the provider. The clinic app does not persist raw recordings or the transcript. It counts attempts and records a consent event. Accepted draft fields can be stored in the chart.
- A draft fills only empty fields. Compare every field with the transcript, including negation, laterality, names and tooth numbers. Correct the draft before enabling saving. Voice errors leave manual entry available. The recording must never serve as the sole record.
- The provider extracts proposed names mentioned in dictation. Custom clinic suggestions use **Catalogue → Rules**. A dentist enters an exact assessment phrase, an active medicine and/or investigation, a clinical reference and confirmation. Rules are clinic-wide. Matching is local and exact after case, spacing and final-period normalisation. No API requests occur while typing. There are no custom clinic rules until a dentist approves them. The demo also has two fictional examples.
- Each suggestion needs an explicit Add action. Confirm the active medicine and complete the prescription directions, or manually add an investigation to the note. Nothing submits a lab order or sends a prescription to a pharmacy. Retired items and pending imports are unavailable for prescription. Test suggestions appear in the signed visit and can appear in its shared summary. The dentist remains responsible for indications, contraindications, allergies, interactions, quantities and patient-specific review. There is no automated clinical validation.

The automated tests simulate provider responses. A separate live check used a synthetic recording and fictional text in the demo. A replacement for any exposed key, permission review and a real microphone check on each supported device are required before routine use.
