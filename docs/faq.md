# Frequently asked questions

## How do I rearrange servers in the Android app?

Touch and hold a server card in the server picker, then drag it to its new
position. Drag near the top or bottom to scroll through a longer list.
The order is saved on this phone and does not change the selected server.
Screen readers also offer **Move up** and **Move down** actions.

## How often do server previews refresh?

The server picker refreshes its previews every 15 seconds while it is open.
Opening a server uses the polling interval configured in the app instead.

## Do I need to pair my phone again periodically?

New Android pairings remain valid until revoked by default. Administrators
can opt into a time limit with `DEVICE_TOKEN_EXPIRE_DAYS`: `0` disables
automatic expiry; a positive number sets the lifetime of new pairings in days.

Existing tokens keep the expiry they were issued with. Updating the server
or app does not renew an expired token. Generate a fresh QR in the web panel
under **Settings → Paired Devices**, then pair the phone again.

## How do I disconnect a lost phone?

Revoke its device entry in the server's web settings. Revocation blocks its
next authenticated request, including tokens without an expiry. Removing a
server from the phone only forgets its local credentials; it does not revoke
the device on the server.

Android connections require HTTPS. Credentials are stored encrypted on the
phone, and pairing binds self-signed certificates through the QR fingerprint.

## Why can't I use a passkey at my server's IP address?

Passkeys require a domain hostname and a browser-trusted HTTPS connection.
Use that same hostname when enrolling and signing in. An IP address or a
self-signed certificate accepted through a browser warning does not provide
the trusted browser context needed for passkeys. Localhost is supported for
development.

Android's QR pairing is separate from browser passkey sign-in. Non-expiring
phone pairings do not change browser session expiry.
