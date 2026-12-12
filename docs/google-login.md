# Login with Google: creating the application on Google

> **Status.** Available from v2.6. This guide prepares the Google side: at the end you have a *client id* and a
> *client secret* to put in the configuration (the `google_login` block, see the end of this page).

Spiderweb uses the standard *OpenID Connect* login: the visitor is sent to Google, proves who they are there,
and comes back to your site with a signed answer. Spiderweb never sees the Google password.
You only ask Google for the basic identity: **`openid`, `email` and `profile`**. Nothing else
(no mail, no Drive, no contacts), and these three need no review by Google.

## What you need

- A Google account (yours; it will own the application).
- **A web site reachable with https and a real domain name**, for example `https://dx.example.org`.
  Google refuses plain `http` and raw IP addresses as return addresses, with the exception of `localhost`, used for tests.
  If your site only works in plain `http`, the registration with username and password keeps working, but the login with Google
  does not (it is shown only when it can work).
- The server of the site must be able to reach Google (it is called to check the login).

Using the site behind a reverse proxy (nginx, Cloudflare...)? Set `proxy_hops` in the configuration
(see *Parameters* in the README), otherwise the application thinks it is in `http` and builds a wrong return address.

## Step by step

The Google console changes its labels now and then: if something is not exactly where it is written here, look for the same word nearby.

### 1. Create a project

1. Open <https://console.cloud.google.com/> and sign in.
2. At the top, open the project selector and press **New project**.
3. Name: for example `Spiderweb login`. Press **Create** and select the new project.

A billing account is normally not needed for the login. If Google asks for one, stop and check what is being enabled.

### 2. Configure the application (Google Auth Platform)

In the menu, open **Google Auth Platform** (it can be under *APIs & Services* → *OAuth consent screen*) and press **Get started**.

1. **App information**: app name (shown to the user when they log in, for example `DX Cluster IU1XXX`) and your email as *User support email*.
2. **Audience**: choose **External** (any Google account can log in).
3. **Contact information**: your email.
4. Accept the policy and press **Create**.

Then, in **Branding**, fill in:

- **Application home page**: `https://dx.example.org/`
- **Application privacy policy link**: `https://dx.example.org/privacy.html`
- **Authorized domains**: your domain, for example `example.org` (the part without `dx.`).
- Logo: optional.

### 3. Allowed data (scopes)

In **Data Access** press **Add or remove scopes** and choose **only**:

- `openid`
- `.../auth/userinfo.email`
- `.../auth/userinfo.profile`

Save. If you add any other scope, Google starts showing an *unverified app* warning to the users.

### 4. Publish the application

In **Audience**, under *Publishing status*, press **Publish app** and confirm: the status becomes **In production**.

- In *Testing*, only the accounts listed as *Test users* can log in (at most 100).
- With only the three scopes above you do not have to submit the application for review.
  If after publishing Google still shows a warning, check in *Data Access* that there are no other scopes.

### 5. Create the client (the credentials)

1. In **Clients** press **Create client**.
2. **Application type**: **Web application**. Name: for example `Spiderweb`.
3. **Authorized JavaScript origins**: leave empty (it is not needed).
4. **Authorized redirect URIs**: press **Add URI** and write exactly:

   ```
   https://dx.example.org/auth/google/callback
   ```

   Rules: `https`, your real domain, no final `/`, no `*`. It must be identical to the one the application uses.
   If the site answers on several addresses (for example `www.` and a test site), add **one URI for each**, with the
   same path. To try the application on your computer, add `http://localhost:5000/auth/google/callback`
   (use the port you really use).
5. Press **Create**.

Google shows the **Client ID** (it ends with `.apps.googleusercontent.com`) and the **Client secret**.
**Copy the secret now**, or download the JSON file: Google may not show it again; in that case you create a new secret
(*Clients* → your client → *Add secret*).

Changes to the addresses can take from a few minutes to some hours before they work.

### 6. Put the credentials in the configuration

Open the administration page of Spiderweb (`/admin`), *Configuration*, and add the block
(the secret is hidden as `********` after saving, like the other passwords):

```json
"google_login": {
    "enabled": true,
    "client_id": "123456789-abcdefg.apps.googleusercontent.com",
    "client_secret": "the-secret-copied-from-google"
}
```

(`redirect_uri` is optional: see the next section.)

or write the same in `local/cfg/config.json` and restart.

**The secret is a password.** Do not write it in the README, in an issue, in a chat or in a repository, and do not
put it in the Docker image (the configuration stays in the mounted `local` folder). If it leaks: in *Clients* create a new
secret, put it in the configuration, then disable the old one.

## Several domains, and no domain in the program

No address is written in the program: the return address is built from the address the visitor used
(`https://<your site>/auth/google/callback`), so every installation works with its own domain.
Each address you use has to be registered in step 5; the *Authorized domains* of step 2 can be the main domain only
(`example.org` covers `www.example.org` and `test.example.org`).

If the address seen by the application is wrong (an unusual proxy), write the exact one in the configuration:
`"redirect_uri": "https://dx.example.org/auth/google/callback"`.

The login with Google is **optional and off by default**. Without the `google_login` block, or with `"enabled": false`,
the application has no Google routes, shows no button and never connects to Google.

## If it does not work

| Message of Google | Cause |
|---|---|
| `Error 400: redirect_uri_mismatch` | The address in the console is different from the one used by the application: check `https`, the domain, the path and the final `/`. Wait a few minutes after a change. If you are behind a proxy, check `proxy_hops`. |
| `Access blocked: this app's request is invalid` | The client is not of type *Web application*, or the application is not configured (step 2). |
| *This app isn't verified* | A scope other than the three of step 3 is requested: remove it. |
| `Error 403: access_denied` for some users | The application is still in *Testing* and the user is not in the test users: publish it (step 4). |
| An account of a company or school cannot log in | The administrator of that Google Workspace blocks external applications: nothing to do on your side. |

## In the configuration

In the administration page (or in `local/cfg/config.json`), at the top level:

```json
"google_login": {
  "enabled": true,
  "client_id": "...apps.googleusercontent.com",
  "client_secret": "..."
}
```

The secret is a password: it is hidden in the administration page, do not publish it. The change needs no restart.
The same client can be used by several sites (`localhost`, `www`, `test`): each one has its own configuration and users.

## How it works for the users

- **Button.** *Continue with Google* appears in the login and registration pages, only when the site is used with https
  (or on `localhost`), because Google refuses plain http. Who uses the site with http can still register with a password.
- **First time.** After Google, the user enters the **callsign** (compulsory, it is the username). Then the account follows
  `registration_mode`: with `approval` an administrator approves it, with `open` it works at once. If the registration is `off`,
  new accounts are not created.
- **Later.** The user logs in with the same Google account, whatever its name or email become.
- **Account page.** Who has a password can link or unlink a Google account; who registered with Google can also set a password
  (needed to unlink Google, otherwise there would be no way to log in).
- **Two-step verification (optional).** Who has a password and a linked Google account can turn it on in the *Profile* page.
  From then on, after the right password the user must also sign in with **the same Google account**; a different Google account
  is refused, and the user has five minutes and one attempt for each password. Turning it on or off needs the same confirmation
  with Google, so a stolen session cannot turn it off. The login *with* Google asks the **password** after Google (same five
  minutes, same limit of failed attempts as the login), so there is never a way in with only one of the two.
  The Google account cannot be unlinked while it is on. If a user loses the Google account, an administrator turns the
  verification off from the *Users* table of the administration page. If the login with Google is switched off on the site, the
  users who have the verification cannot log in with the password until it is switched on again or an administrator turns their
  verification off. The account chooser is always shown; Google does not tell the site whether its own second factor was used.
- **SameSite.** When the login with Google is enabled, the session cookie is `SameSite=Lax` instead of `Strict`: Google sends the
  visitor back with a navigation from another site, and a Strict cookie would not arrive. It is still not sent with forms or requests
  of other sites.
- **Security.** The request uses `state`, `nonce` and PKCE (S256). Only an email that Google has verified is accepted.

## What the site keeps

For each user who logs in with Google: the Google **user id** (it links the Google account to the account of the site).
The **email address** of the Google account is kept only while the registration waits for the approval, to let the administrator
contact the user, and it is deleted when the request is answered. The accounts are linked only by the Google user id, never
by the email address, so nobody can take an account by registering with the same email.

## Sources

- [Manage OAuth clients](https://support.google.com/cloud/answer/15549257) (rules of the redirect addresses)
- [Manage app audience](https://support.google.com/cloud/answer/15549945) (testing and production)
- [Production readiness for OAuth](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview)
