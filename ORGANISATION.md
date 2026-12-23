# Organisation console

Open [live administration](https://asyncclinic-phones-136071908493.asia-south1.run.app/admin). The phone service mounts the console only when `ADMIN_LOGIN=1`. Keep the scheduler service private. The console uses a separate owner account and a 30-minute session. Clinical and patient sessions do not grant administrator access.

## First sign-in

1. On the Windows computer where the invitation was created, run `.\Get-AdminSetup.ps1` from the project folder in a private PowerShell window. The code is protected by Windows DPAPI and expires after 24 hours. Do not share screenshots or send it in chat.
2. Select **Set up administrator**. Enter the invited Indian mobile number and setup code. Store the displayed time-based key in an authenticator app. Confirm its six-digit code and set a unique 15–128 character password.
3. Wait for a new authenticator code and sign in with the mobile number or linked email, password and new code. Email serves as an app username. The app does not change Gmail credentials or Google Cloud roles.
4. **Change password** requires the current password and ends every administrator session. Keep the authenticator accessible. After five failed sign-ins wait 15 minutes.

## Operations

An authorised project operator creates a new owner invitation with `.\deploy\New-AdminInvite.ps1 -Phone $mobile -Email $email`. Each new invitation replaces the local setup file, so finish one enrollment before issuing another. Active accounts cannot be overwritten by this command. Repeat for the same email and number only if the unused invitation expires. Protect access to this Windows profile and its Google Cloud credentials.

For the existing live phone service, deploy the private build with `.\deploy\private.ps1` and then use `.\.venv\Scripts\python.exe -m deploy.phones update-public`. This updates the live image and enables the admin sign-in without changing service IAM. To remove external admin routes, set `ADMIN_LOGIN=0` on the phone service. Keep `PHONE_ACCESS=1`.

The [local demo](http://127.0.0.1:8766/admin) uses mobile `9000000099` and passphrase `demo-owner-only`, with an empty authenticator field. Use only fictional data there.

## Onboard a clinic

1. **New clinic** needs a display name. The default is a 30-day trial. Choose a different subscription state or end date as needed. When restricted or closed, intake stops and existing records remain available. Subscription changes do not collect payments.
2. Select a clinic and choose **Invite staff**. Enter a name, Indian mobile and role. Share the activation link and the 24-hour single-use code privately. Confirm the clinic and recipient. Share the code separately from the link.
3. The recipient sets a personal password, enters the setup key into a time-based authenticator and confirms the current six-digit code. Wait for a fresh code to sign in.
4. For each authorised dentist, use **Prescribing** only after independently verifying credentials and the clinic's approval. Clear the registration number to revoke this permission. The older deployment-wide prescriber setting remains a fallback for legacy accounts.
5. **Disable** revokes staff sessions and pending invitations. **Reinvite** provisions a new code for a disabled account. Existing staff accounts created before the roster feature may need administrative migration. Keep old operator tools for those accounts.
6. Share the clinic's patient portal link with patients alongside their individual chart invitations. Patients need their own access grant.

Each new clinic receives its own Firestore records collection and login namespace. The original clinic retains its current URLs and records. Clinic selection uses the URL prefix, never a patient-provided database name. The mobile app still models one shared chair per clinic. Staff sessions, charts, appointment books and catalogues remain clinic-specific. The private scheduler dispatches for enrolled clinics. Check the scheduler deadline, notification delivery and Firestore usage as clinic count grows.
