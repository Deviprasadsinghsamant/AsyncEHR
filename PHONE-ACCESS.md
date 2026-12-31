# Phone access for AsyncBros Sol.

The clinic's service `asyncclinic` stays private, including its scheduled notification endpoint. The separate `asyncclinic-phones` service uses the same container image and same Firestore database. Both use the Mumbai region, a minimum of zero and a maximum of one instance per revision. The phone service initially requires Google IAM. Only the explicit `publish` action below opens it to the internet. The phone site does not expose the scheduler route.

## Review before opening

1. Use [the local fictional demo](http://127.0.0.1:8766/desk) to review the screens. Use `.\deploy\proxy.ps1` for the private deployment. The deployed version always writes to live Firestore. Do not enter fictional patient data there.
2. Create each named staff account privately with `.\.venv\Scripts\python.exe -m backend.admin.staff_setup`. The project is `asyncclinicehr` and clinic ID is `asyncbros`. Keep passwords, QR codes, authenticator setup strings and service credentials private.
3. In a trusted PowerShell window, run `.\.venv\Scripts\python.exe -m backend.admin.enroll` for each staff member. On their phone, use a TOTP authenticator with a time-based key and 6 digits. Enter the setup string directly into the device and confirm the code in the terminal. Clear the terminal and its scrollback after setup. This revokes previous sessions. Wait for the next 30-second code. The phone service denies staff logins without pairing. Resetting a staff password requires pairing again. Verify identity independently before reset or device replacement. Firestore administrators can access enrollment secrets. Keep operator access tightly restricted.
4. Through the private clinic, test a real staff login, check role permissions, and review the [release gates](DEPLOYMENT.md#before-real-patient-use). Arrange a privacy, file processing, clinical and security review, recovery test, and an incident contact. Review project and billing account IAM. Protect the Google account with MFA. Configure a budget and monitor requests. Any internet-accessible endpoint can incur charges, including from failed logins. Budget alerts do not cap usage. Keep access closed if zero additional cost is mandatory.
5. Run the read-only preflight below. It verifies the default deny-all Firestore client rules, private service access, expected release marker and pinned image. It cannot certify the application, hosting costs or clinic operating procedures.

```powershell
.\.venv\Scripts\python.exe deploy\phones.py check
```

## Publish only after approval

From the project root with an authorised operator account, run this one command **only when ready to expose the sign-in site**.

```powershell
.\.venv\Scripts\python.exe deploy\phones.py publish
```

The release utility compares both image digests, checks the staged service has one matching traffic destination, verifies phone MFA mode and requires anonymous access to be blocked before launch. It then grants Cloud Run invocation to `allUsers` **only on asyncclinic-phones**. This makes the app shell and sign-in endpoints internet accessible. The application still checks credentials, role, chart ownership and delegate scope. After publishing, the script probes authentication and the disabled worker and attempts to remove the grant if a probe fails. If an organisation policy disallows public invocation, contact the organisation administrator.

Use the staff and patient HTTPS addresses printed by the command. Patients need a dentist-issued activation ID and 15-minute invitation code. A patient's login uses the access ID and a passphrase. Staff use mobile number, password and current authenticator code. Never distribute a Google account or proxy. Open the site on the phone, use its browser's Add to Home Screen option if supported, and opt into reminders on that origin. Test login, logout, permissions and push separately. Do not reuse the same browser profile for different people.

## Close or update

Remove public invocation immediately with this command. Check that the published address returns 403 without Google authentication. Removing access does not revoke application sessions or erase previously downloaded copies. Disable compromised accounts and revoke grants separately.

```powershell
.\.venv\Scripts\python.exe deploy\phones.py close
```

To upgrade, first close a public phone service. Test locally, run `.\deploy\private.ps1` and then `.\.venv\Scripts\python.exe deploy\phones.py stage`. This prepares a **private** service using the current pinned container and public Firebase client settings. Verify the release and reapply any approved optional integrations before publishing. The staging allowlist excludes the scheduler secret, voice and prescribing configuration. Never assign traffic to an older unprotected revision. See [Cloud Run access](https://cloud.google.com/run/docs/authenticating/public), [Cloud Run costs](https://cloud.google.com/run/pricing) and [Firebase quotas](https://firebase.google.com/docs/firestore/quotas).

## Operational limits

Each visitor may make 18 sign-in attempts and 180 other requests a minute. The service as a whole accepts 60 sign-in attempts and 360 other requests a minute. Account failures are also tracked in Firestore. Instance replacements reset in-memory limits. These limits do not provide perimeter denial-of-service protection. The single-chair pilot uses a common service identity and database. Avoid exposing this deployment to other clinics. Use device locks and sign out after each session. Authentication cookies expire after eight hours. The clinic remains responsible for access control, audit review, device security and patient support.

## Public address

`https://healthcare.asyncbros.in` is a Firebase Hosting site in project `asyncclinicehr`. [firebase.json](firebase.json) lists the sign-in, workspace and display pages and their files, which Hosting serves itself so they open while the app wakes. All clinic data, the owner console and hospital pages are forwarded to the `asyncclinic-phones` service. The `run.app` address continues to work and serves its own copy. The frontend build writes both copies. Every application release ends with `firebase deploy --only hosting --project asyncclinicehr`.

Hosting forwards only a cookie named `__session`. [edge.py](backend/auth/edge.py) carries the app's cookies inside it when a request comes from `CLINIC_PUBLIC_URL`, which `deploy/phones.py` sets on the phone service. Hosting ends requests after 60 seconds. Never add files to `hosting/site`, because static files take precedence over the app. `tests/test_hosting.py` checks that pages and security headers match the app and that data routes are never served by Hosting.
