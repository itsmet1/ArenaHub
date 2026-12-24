# Running the demo from a laptop

ArenaHub runs entirely on one laptop. Phones on the same Wi-Fi open it in their browser, so you need no
server, domain or internet connection. The steps and timing of the live demo itself are in
[`REPORT_OUTLINE.md`](REPORT_OUTLINE.md#demo-script-6-minutes).

## What you need

- The laptop, with the project set up once:
  - `pnpm install`;
  - the backend virtualenv;
  - the MediaMTX binary in `media/`.

  See [`README.md`](../README.md#run-it-locally) and `backend/README.md` §2.
- 2–3 phones (scorer, viewer, camera). Any recent Android or iPhone browser works; nothing to install.
- **A phone hotspot** (from a phone that isn't the scorer's: the demo puts the scorer's phone in
  airplane mode), or your own Wi-Fi router. Campus and eduroam Wi-Fi often stop devices from reaching
  each other, so the phones wouldn't find the laptop. Put the laptop and every phone on the hotspot. The
  demo doesn't need the internet, so mobile data use is tiny.
- The projector connected to the laptop.

## One command

```bash
pnpm demo            # start everything
pnpm demo --reset    # reload the demo data first (deletes everything in the database)
```

It does the following:
1. Builds the app.
2. Starts the API, MediaMTX and the site.
3. Prints the addresses, with a QR code for the phones:
   - `http://<laptop-ip>:3000`: for everyone (watching, scoring, organizing);
   - `https://<laptop-ip>:3443`: only for the **Studio** on a phone, because browsers allow the camera only
     over https. The certificate is self-signed: accept the warning once on each phone (Chrome:
     *Advanced → Proceed*; Safari: *Show details → visit this website*).

**Ctrl+C** stops everything. It uses the database in `backend/.env` (or SQLite if there's none). Stop any
`pnpm dev` / `dev:api` / `dev:media` first, because they use the same ports.

## Rehearse (the day before, on the same hotspot)

1. `pnpm demo --reset`.
2. In a second terminal, run `pnpm demo:check`. It acts as three phones on the Wi-Fi address:
   - one browses and opens the scorer console;
   - one broadcasts a camera from the Studio over https;
   - one watches the video.

   It ends with `all checks passed`, and deletes the test channel it made.
3. On each real phone, scan the QR code and sign in. On the camera phone, open the https address and
   accept the certificate.
4. **macOS** asks once whether to allow incoming connections for `node`, `Python` and `mediamtx`: choose
   **Allow**. On **Windows**, allow them on *Private networks*.
5. Run through the demo script once, with a timer.

## On the day

1. Connect the laptop and the phones to the hotspot, then run `pnpm demo --reset` (about a minute).
2. Sign in on each device:

   | Device | Account | Open |
   |---|---|---|
   | Laptop (projector) | `organizer@arenahub.dev` | the tournament list |
   | Phone 1 | `scorer@arenahub.dev` | **My matches** |
   | Phone 2 | `viewer@arenahub.dev` | **Following** |
   | Laptop, second browser profile | `admin@arenahub.dev` | **Admin** |
   | Phone 3 (optional camera) | `organizer@arenahub.dev`, on the **https** address | the Studio |

   The password for all of them is `arena123`.
3. Turn on Do Not Disturb on the phones, and stop the laptop going to sleep.

## If something goes wrong

| Problem | Fix |
|---|---|
| A phone can't open the address | Is it on the same hotspot as the laptop? Is the firewall allowing it? Type the IP exactly as printed. |
| The printed address is wrong (VPN, several networks) | Run `DEMO_HOST=<the right IP> pnpm demo` (on Windows, `set DEMO_HOST=…` first). |
| "Already in use" when starting | An earlier `pnpm dev` or demo is still running. Stop it, or restart the laptop. |
| The camera won't start in the Studio | Use the **https** address (`:3443`) and allow camera access when the browser asks. |
| Video doesn't play on a phone | Wait a few seconds: it switches to the slower fallback by itself. Check the laptop firewall allows `mediamtx`. |
| The scorer's phone shows *Offline* | Keep scoring. Everything is sent when the connection comes back. (This is part of the demo, too.) |
| Nothing works | Show the recorded backup ([`REPORT_OUTLINE.md`](REPORT_OUTLINE.md#demo-script-6-minutes)), or run the whole demo on the laptop alone at `http://localhost:3000`, in separate browser windows. |
